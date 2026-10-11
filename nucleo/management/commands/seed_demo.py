"""Dados de demonstração para olhar as telas da E3.5 no navegador (E3.x6, §17.8).

Ferramenta de desenvolvimento: RECUSA rodar fora do `DEBUG` (o portão é a
primeira linha, antes de qualquer acesso ao banco) e é IDEMPOTENTE — cada peça é
"procura pela chave natural, cria pelo serviço se não existe". Nada é criado com
`.objects.create` onde há serviço com validação ou lock: parada por
`declarar_parada` (teto de vans), reserva por `criar_reserva`, matriz por
`gerar_matriz`, e assim por diante. O que não tem serviço (Empresa, Membro,
ItemCatalogo) passa por `full_clean()`.

Rodar de novo no mesmo dia não cria nada; num dia seguinte só completa a janela
de 7 dias. As senhas são geradas a cada execução e impressas ao fim — senha de
usuário que já existe não é recuperável do hash, e trocar garante que o que sai
no terminal sempre entra. Nenhuma senha no código.
"""

import datetime
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from agendamentos.models import STATUS_ATIVOS, ParadaMovel
from agendamentos.services.parada_movel import declarar_parada
from agendamentos.services.reserva import ItemMovel, criar_reserva
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import definir_ancora, gerar_matriz
from contas.models import Membro, PerfilCliente
from contas.services import criar_endereco
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, Van
from fornecedores.services import criar_atendimento_regiao, criar_van, derivar_regiao_do_endereco
from nucleo.tempo import hoje_parede
from pets.models import Especie, Pet, Porte, Raca, Sexo
from pets.services import criar_pet
from regioes.models import Regiao

# `.test` é TLD reservado (RFC 2606): o e-mail nunca chega a caixa de ninguém.
DOMINIO = "pethub.test"

# CNPJs que não existem (dígito verificador inválido de propósito) — nunca
# colidem com uma empresa real que alguém cadastre depois no mesmo banco.
CNPJ_EMPRESA_A = "99999999000101"
CNPJ_EMPRESA_B = "99999999000102"

# As duas células de cão pedidas: pequeno de pelagem longa (Shih Tzu) e médio de
# pelagem dupla (Spitz). Como strings — o que sai do banco é `str`, e o que sai
# de `gerar_matriz` é o membro do enum.
CELULAS = [("PEQUENO", "LONGO"), ("MEDIO", "DUPLO")]

# (slug, preço base em centavos, duração base em minutos) — a célula PEQUENO é a
# base; MEDIO sai ×1,25. Com o banho em 60 min e a vaga em 120, o Spitz com os
# três serviços compõe 115 → 120 e cabe justo (regra B, §10.9).
OFERTA_MOVEL_1 = [("banho", 6000, 60), ("tosa-higienica", 3000, 20), ("corte-unhas", 2000, 10)]
OFERTA_MOVEL_2 = [("banho", 7000, 60), ("tosa-higienica", 3500, 20)]
# O corte de unhas vem incluso no banho — só no pequeno de pelagem longa; no
# médio de pelagem dupla ele é cobrado (`catalogo-servicos.md` §5.2).
INCLUSOS = {("corte-unhas", "PEQUENO", "LONGO")}

# O mesmo par de horários todo dia: uma parada de 1 vaga às 9h e uma de 2 às
# 14h. Blocos de 120 min nunca se sobrepõem (9h–11h, 14h–16h), então rodar num
# dia seguinte não estoura o teto de vans (§3.5.5.6).
PARADAS_DO_DIA = [(datetime.time(9), 1), (datetime.time(14), 2)]
DIAS_A_FRENTE = 7

ENDERECO_DO_TUTOR = {"cep": "09710-010", "logradouro": "Rua Marechal Deodoro", "numero": "401"}
ENDERECO_DO_OCUPANTE = {"cep": "09710-010", "logradouro": "Rua Marechal Deodoro", "numero": "403"}
OBSERVACAO_DO_THOR = "Tem medo de secador — secar com toalha antes."


class Command(BaseCommand):
    help = "Cria dados de demonstração para testar as telas da E3.5 (só com DEBUG=True)."

    def handle(self, *args, **opcoes):
        if not settings.DEBUG:
            raise CommandError(
                "seed_demo só roda com DEBUG=True: cria usuários com senha conhecida e dados de mentira."
            )
        with transaction.atomic():
            senhas = self._semear()
        self._imprimir(senhas)

    # ─── O cenário ───

    def _semear(self):
        sao_bernardo = self._cidade("São Bernardo do Campo")
        banho = Servico.objects.get(slug="banho")

        empresa_a = self._empresa("Banho na Porta Ltda (demo)", CNPJ_EMPRESA_A)
        empresa_b = self._empresa("Tosa Itinerante Ltda (demo)", CNPJ_EMPRESA_B)
        movel_1 = self._movel(empresa_a, "Banho na Porta (demo)", sao_bernardo)
        movel_2 = self._movel(empresa_b, "Tosa Itinerante (demo)", sao_bernardo)
        for apelido, placa in [("Van 1", "DEM1A01"), ("Van 2", "DEM1A02")]:
            self._van(movel_1, apelido, placa)
        self._van(movel_2, "Van 1", "DEM2B01")
        self._catalogar(movel_1, OFERTA_MOVEL_1)
        self._catalogar(movel_2, OFERTA_MOVEL_2)

        senhas = {}
        tutor_user = self._usuario("tutor", senhas, "Tutor")
        dono_user = self._usuario("dono", senhas, "Dono")
        self._usuario("admin", senhas, "Superusuário", superusuario=True)
        # Sem senha: só existe para ocupar a vaga das 9h (ver `_lotar_primeira_parada`).
        ocupante_user = self._usuario("ocupante", senhas, None)

        if not Membro.objects.filter(user=dono_user, empresa=empresa_a).exists():
            membro = Membro(user=dono_user, empresa=empresa_a, papel=Membro.Papel.DONO)
            membro.full_clean()
            membro.save()

        tutor = self._cliente(tutor_user, "11999990001", ENDERECO_DO_TUTOR)
        self._pet(
            tutor,
            "Thor",
            "Shih Tzu",
            "8.00",
            datetime.date(2022, 1, 15),
            sexo=Sexo.MACHO,
            observacoes_permanentes=OBSERVACAO_DO_THOR,
        )
        self._pet(
            tutor, "Mel", "Spitz Alemão (Lulu da Pomerânia)", "12.00", datetime.date(2023, 5, 20), sexo=Sexo.FEMEA
        )

        ocupante = self._cliente(ocupante_user, "11999990002", ENDERECO_DO_OCUPANTE)
        pipoca = self._pet(ocupante, "Pipoca", "Shih Tzu", "6.00", datetime.date(2022, 3, 10))

        paradas = self._paradas(movel_1, sao_bernardo)
        self._lotar_primeira_parada(movel_1, paradas[0], ocupante, pipoca, banho)
        return senhas

    # ─── Peças, cada uma "procura, senão cria pelo serviço" ───

    def _cidade(self, nome):
        try:
            return Regiao.objects.get(nome=nome, uf="SP", tipo=Regiao.Tipo.CIDADE)
        except Regiao.DoesNotExist:
            raise CommandError(f"Região '{nome}' não existe — rode `migrate` antes (regioes/0002).") from None

    def _empresa(self, razao_social, cnpj):
        empresa = Empresa.objects.filter(cnpj=cnpj).first()
        if empresa is None:
            empresa = Empresa(razao_social=razao_social, cnpj=cnpj)
            empresa.full_clean()
            empresa.save()
        return empresa

    def _movel(self, empresa, nome, regiao):
        fornecedor = Fornecedor.objects.filter(empresa=empresa, nome=nome).first()
        if fornecedor is None:
            fornecedor = Fornecedor(
                empresa=empresa,
                nome=nome,
                tipo=Fornecedor.Tipo.MOVEL,
                endereco_cep="09710-000",
                endereco_logradouro="Rua Marechal Deodoro",
                endereco_numero="100",
                endereco_bairro_texto="Centro",
                duracao_vaga_minutos=120,
            )
            derivar_regiao_do_endereco(fornecedor)
            fornecedor.full_clean()
            fornecedor.save()
        if not AtendimentoRegiao.objects.filter(
            fornecedor=fornecedor, regiao=regiao, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
        ).exists():
            criar_atendimento_regiao(fornecedor, regiao, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        return fornecedor

    def _van(self, fornecedor, apelido, placa):
        if not Van.objects.filter(fornecedor=fornecedor, apelido=apelido).exists():
            criar_van(fornecedor, apelido, placa)

    def _catalogar(self, fornecedor, oferta):
        """Um `ItemCatalogo` por serviço e, dele, só as `CELULAS` — `gerar_matriz`
        gera a espécie inteira, e a demonstração quer duas células, não vinte.
        Célula que já existe não é tocada: o dono pode ter reajustado o preço."""
        for slug, preco_centavos, duracao_minutos in oferta:
            servico = Servico.objects.get(slug=slug)
            item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
            geradas = {
                (str(celula.porte), str(celula.pelagem)): celula
                for celula in gerar_matriz(
                    item,
                    Especie.CAO,
                    preco_centavos,
                    duracao_minutos,
                    PrecoServico.Modo.COBRADO,
                    multiplicadores_porte={Porte.MEDIO: 1.25},
                    multiplicadores_pelagem={},
                    portes_atendidos=[Porte.PEQUENO, Porte.MEDIO],
                )
            }
            existentes = {(str(p), str(pe)) for p, pe in item.precos.values_list("porte", "pelagem")}
            novas = []
            for porte, pelagem in CELULAS:
                if (porte, pelagem) not in geradas:
                    # Serviço bloqueado para a pelagem (§5.7): a demonstração ficaria sem a célula em silêncio.
                    raise CommandError(f"'{slug}' não gera a célula {porte}/{pelagem} — bloqueio de aplicabilidade?")
                if (porte, pelagem) in existentes:
                    continue
                celula = geradas[(porte, pelagem)]
                if (slug, porte, pelagem) in INCLUSOS:
                    celula.modo = PrecoServico.Modo.INCLUSO
                novas.append(celula)
            PrecoServico.objects.bulk_create(novas)
            if slug == "corte-unhas" and item.incluido_em_id is None:
                definir_ancora(item, Servico.objects.get(slug="banho"))

    def _usuario(self, apelido, senhas, papel, superusuario=False):
        """`papel=None` = conta sem senha utilizável, que não é impressa. As
        outras trocam de senha a cada execução."""
        email = f"{apelido}@{DOMINIO}"
        Usuario = get_user_model()
        usuario = Usuario.objects.filter(username=email).first()
        senha = secrets.token_urlsafe(12) if papel is not None else None
        if usuario is None:
            if superusuario:
                usuario = Usuario.objects.create_superuser(username=email, email=email, password=senha)
            else:
                usuario = Usuario.objects.create_user(username=email, email=email, password=senha)
        elif papel is not None:
            usuario.set_password(senha)
            usuario.save()
        if papel is not None:
            senhas[email] = (papel, senha)
        return usuario

    def _cliente(self, usuario, telefone, endereco):
        cliente, _ = PerfilCliente.objects.get_or_create(user=usuario, defaults={"telefone": telefone})
        if not cliente.enderecos.filter(cep=endereco["cep"].replace("-", ""), numero=endereco["numero"]).exists():
            criar_endereco(cliente, bairro_texto="Centro", apelido="Casa", padrao=True, **endereco)
        return cliente

    def _pet(self, cliente, nome, raca, peso_kg, data_nascimento, **campos):
        pet = Pet.objects.filter(cliente=cliente, nome=nome).first()
        if pet is None:
            pet = criar_pet(
                cliente=cliente,
                nome=nome,
                especie=Especie.CAO,
                raca=Raca.objects.get(nome=raca, especie=Especie.CAO),
                peso_kg=peso_kg,
                data_nascimento=data_nascimento,
                acostumado_banho=True,
                **campos,
            )
        elif pet.sexo is None and campos.get("sexo") is not None:
            # Banco de demonstração antigo, anterior ao campo: completa o que falta.
            # Sexo já declarado nunca é sobrescrito — o que o dono mexeu não é tocado.
            pet.sexo = campos["sexo"]
            pet.save(update_fields=["sexo"])
        return pet

    def _paradas(self, fornecedor, regiao):
        """As paradas dos próximos `DIAS_A_FRENTE` dias, por `declarar_parada`
        (lock e teto de vans). Devolve as do primeiro dia — a das 9h é a que a
        reserva lota."""
        hoje = hoje_parede()
        primeiro_dia = []
        for dias in range(1, DIAS_A_FRENTE + 1):
            for horario, vagas in PARADAS_DO_DIA:
                parada = ParadaMovel.objects.filter(
                    fornecedor=fornecedor, regiao=regiao, data=hoje + datetime.timedelta(days=dias), horario_inicio=horario
                ).first()
                if parada is None:
                    parada = declarar_parada(
                        ParadaMovel(
                            fornecedor=fornecedor,
                            regiao=regiao,
                            data=hoje + datetime.timedelta(days=dias),
                            horario_inicio=horario,
                            vagas=vagas,
                        )
                    )
                if dias == 1:
                    primeiro_dia.append(parada)
        return primeiro_dia

    def _lotar_primeira_parada(self, fornecedor, parada, ocupante, pet, banho):
        """A parada das 9h de amanhã tem 1 vaga; a reserva do ocupante a ocupa, e
        a busca tem de pular para a das 14h ("próxima vaga"). Reserva de outro
        cliente, para o tutor da demonstração não nascer com uma que ele não fez."""
        if parada.agendamentos.filter(status__in=STATUS_ATIVOS).exists():
            return
        criar_reserva(
            ocupante,
            fornecedor,
            [ItemMovel(pet=pet, parada=parada, servicos=[banho])],
            endereco=ocupante.enderecos.get(),
        )

    # ─── Saída ───

    def _imprimir(self, senhas):
        self.stdout.write(self.style.SUCCESS("\nDados de demonstração prontos. Entre em /entrar/ com:\n"))
        self.stdout.write(f"  {'PAPEL':<14}{'USUÁRIO':<26}SENHA")
        for usuario, (papel, senha) in senhas.items():
            self.stdout.write(f"  {papel:<14}{usuario:<26}{senha}")
        self.stdout.write(
            self.style.WARNING("\nAs senhas mudam a cada execução — a mais recente é a que vale. Não use fora do desenvolvimento.")
        )
