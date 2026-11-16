"""Dados de demonstração para olhar as telas da E3.5 no navegador (E3.x6, §17.8),
com o cenário completo de fornecedores FIXO e MÓVEL (27/10/2026).

Ferramenta de desenvolvimento: RECUSA rodar fora do `DEBUG` (o portão é a
primeira linha, antes de qualquer acesso ao banco) e é IDEMPOTENTE — cada peça é
"procura pela chave natural, cria pelo serviço se não existe". Nada é criado com
`.objects.create` onde há serviço com validação ou lock: parada por
`declarar_parada` (teto de vans), reserva por `criar_reserva`, matriz por
`gerar_matriz`, van e veículo por `criar_van`/`criar_veiculo`, horário da loja por
`criar_regra_disponibilidade`, e assim por diante. O que não tem serviço (Empresa,
Fornecedor, Profissional, Membro, ItemCatalogo) passa por `full_clean()` ou é uma
linha simples.

Rodar de novo no mesmo dia não cria nada; num dia seguinte só completa a janela
de 7 dias. Uma única senha é gerada por execução, vale para todos os logins do
cenário (inclusive os que já existiam) e é impressa ao fim com a tabela de quem
entra onde — senha de usuário que já existe não é recuperável do hash, e trocar
garante que o que sai no terminal sempre entra. Nenhuma senha no código.

Flags: sem flag (ou `--fixo --movel`) = tudo; `--fixo` e `--movel` pedem só um
dos lados. A base (admin, tutor, ocupante, pets, endereços) e a Empresa mista
(Família Pet) entram sempre. Flag nunca apaga nada.

No fim, `_autoverificar` confere o que o cenário não pode violar e levanta
`CommandError` — dentro da transação, então a carga inteira é desfeita.
"""

import datetime
import secrets
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.urls import reverse

from agendamentos.models import STATUS_ATIVOS, Agendamento, ParadaMovel, RegraDisponibilidade
from agendamentos.services.disponibilidade import criar_regra_disponibilidade, horarios_livres_fixo
from agendamentos.services.parada_movel import TetoDeVansEstourado, conferir_teto, declarar_parada
from agendamentos.services.reserva import ItemFixo, ItemMovel, criar_reserva
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento, definir_ancora, gerar_matriz
from contas.models import Membro, PerfilCliente
from contas.services import criar_endereco
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, PoliticaCondicao, Profissional, Van
from fornecedores.services import (
    criar_atendimento_regiao,
    criar_van,
    criar_veiculo,
    derivar_regiao_do_endereco,
)
from nucleo.tempo import hoje_parede
from pets.models import PORTES_POR_ESPECIE, Especie, Pelagem, Pet, Porte, Raca, Sexo
from pets.services import criar_pet
from regioes.models import Regiao

# `.test` é TLD reservado (RFC 2606): o e-mail nunca chega a caixa de ninguém.
DOMINIO = "pethub.test"

# Todo login do cenário que recebe a senha da execução, na ordem da tabela final.
# `ocupante` fica de fora de propósito: sem senha utilizável, nunca impresso.
LOGINS = [
    "tutor",
    "dono",
    "dono.tosa",
    "dono.solo",
    "dono.frota",
    "op.frota.scs",
    "dono.patinhas",
    "dono.patinhas.sa",
    "dono.amigofiel",
    "op.amigofiel",
    "dono.banhocia",
    "dono.familia",
    "admin",
]
OCUPANTE = "ocupante"

# CNPJs dos dois móveis antigos: dígito verificador inválido de propósito — nunca
# colidem com uma empresa real que alguém cadastre depois no mesmo banco. Ficam
# como estão. As empresas novas usam `_cnpj`, com dígito verificador válido.
CNPJ_EMPRESA_A = "99999999000101"
CNPJ_EMPRESA_B = "99999999000102"

# Nomes dos fornecedores novos — também a chave natural de cada um.
FROTA_SBC = "Frota — SBC"
FROTA_SCS = "Frota — SCS"
BANHO_SOLO = "Banho Solo (demo)"
PATINHAS_SA = "Patinhas — SA"
PATINHAS_SCS = "Patinhas — SCS"
AMIGO_FIEL = "Pet Shop Amigo Fiel (demo)"
BANHO_E_CIA = "Banho & Cia (demo)"
FAMILIA_LOJA = "Família — loja"
FAMILIA_VAN = "Família — van"

# As duas células de cão pedidas dos móveis antigos: pequeno de pelagem longa
# (Shih Tzu) e médio de pelagem dupla (Spitz). Como strings — o que sai do banco
# é `str`, e o que sai de `gerar_matriz` é o membro do enum.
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

# O catálogo "completo" dos fornecedores novos: os 11 serviços, preço (centavos)
# e duração (min) da célula de fator 1 — cão MINI de pelo CURTO. `gerar_matriz`
# escala os dois pelos multiplicadores abaixo (§3.4.4).
OFERTA_COMPLETA = [
    ("banho", 4500, 35),
    ("tosa-higienica", 2500, 15),
    ("tosa-maquina", 5500, 45),
    ("tosa-tesoura", 8000, 75),
    ("hidratacao", 3000, 20),
    ("desembolo", 3500, 30),
    ("trimming", 9000, 90),
    ("stripping", 12000, 120),
    ("corte-unhas", 1800, 10),
    ("limpeza-ouvido", 1500, 10),
    ("escovacao-dentes", 1500, 10),
]
# O Banho Solo (vaga de 60 min) tem o banho calibrado para a regra B: 40 min base
# → pequeno/longo 57,6 → 60 (cabe) e médio/duplo 83,2 → 85 (não cabe).
OFERTA_BANHO_SOLO = [("banho", 4000, 40), ("tosa-higienica", 2500, 15)]
MULTIPLICADORES_PORTE = {
    Especie.CAO: {Porte.MINI: 1, Porte.PEQUENO: 1.2, Porte.MEDIO: 1.6, Porte.GRANDE: 2.2, Porte.GIGANTE: 3},
    Especie.GATO: {Porte.PEQUENO: 1, Porte.MEDIO: 1.1, Porte.GRANDE: 1.3},
}
MULTIPLICADORES_PELAGEM = {
    Especie.CAO: {
        Pelagem.CURTO: 1,
        Pelagem.DUPLO: 1.3,
        Pelagem.LONGO: 1.2,
        Pelagem.ENCARACOLADO: 1.3,
        Pelagem.DURO: 1.2,
    },
    Especie.GATO: {Pelagem.CURTO: 1, Pelagem.LONGO: 1.3},
}
# Declaração do fornecedor, não regra da plataforma (a tabela de aplicabilidade,
# §5.7, não é tocada): trimming e stripping são o trabalho do pelo duplo e do
# duro, e não se vendem para gato.
PELAGENS_DO_SERVICO = {
    "trimming": {Pelagem.DUPLO, Pelagem.DURO},
    "stripping": {Pelagem.DUPLO, Pelagem.DURO},
}
SEM_GATO = {"trimming", "stripping"}
# O corte de unhas vem incluso no banho dos portes menores (`catalogo-servicos.md` §5.1).
PORTES_COM_UNHAS_INCLUSAS = {Porte.MINI, Porte.PEQUENO}

# Teto do laço que enche a agenda do fixo: horário de 30 em 30 min das 9h às 13h
# são, no máximo, 8 reservas. Passar de muito disso é um laço que não converge.
LIMITE_DE_RESERVAS_DO_OCUPANTE = 50
# Taxi dog (§3.5.4): deslocamento médio e teto de tempo fora de casa, em minutos.
DESLOCAMENTO_MEDIO_MINUTOS = 20
TETO_TEMPO_FORA_MINUTOS = 240

ENDERECO_DO_TUTOR = {
    "cep": "09710-010",
    "logradouro": "Rua Marechal Deodoro",
    "numero": "401",
    "bairro_texto": "Centro",
    "apelido": "Casa",
    "padrao": True,
}
# Um endereço em cada cidade do piloto e um CEP de Diadema, fora das três faixas
# curadas (`regioes/0002`) — a região dele é nula, e a plataforma não promete.
OUTROS_ENDERECOS_DO_TUTOR = [
    {"cep": "09010-140", "logradouro": "Rua das Acácias", "numero": "120", "bairro_texto": "Centro", "apelido": "Trabalho"},
    {"cep": "09510-100", "logradouro": "Rua das Hortênsias", "numero": "88", "bairro_texto": "Centro", "apelido": "Casa da mãe"},
    {"cep": "09910-100", "logradouro": "Avenida dos Ipês", "numero": "1500", "bairro_texto": "Centro", "apelido": "Fora da região"},
]
ENDERECO_DO_OCUPANTE = {
    "cep": "09710-010",
    "logradouro": "Rua Marechal Deodoro",
    "numero": "403",
    "bairro_texto": "Centro",
    "apelido": "Casa",
    "padrao": True,
}
# O ocupante também reserva em São Caetano (Frota — SCS): a van só atende
# endereço da cidade da vaga.
ENDERECO_DO_OCUPANTE_EM_SCS = {
    "cep": "09510-200",
    "logradouro": "Rua das Hortênsias",
    "numero": "90",
    "bairro_texto": "Centro",
    "apelido": "Casa em São Caetano",
}
OBSERVACAO_DO_THOR = "Tem medo de secador — secar com toalha antes."

# Os pets novos do tutor: (nome, raça, espécie, peso, anos de idade, campos).
# `pelagem` explícita onde a raça não sugere (SRD) — e "São Bernardo" não está
# na tabela fechada de raças, então o Beethoven é SRD de pelagem dupla.
PETS_DO_TUTOR = [
    ("Bidu", "Beagle", Especie.CAO, "10.00", 3, {"sexo": Sexo.MACHO}),
    ("Fifi", "Poodle", Especie.CAO, "7.00", 3, {"sexo": Sexo.FEMEA}),
    ("Zeca", "Schnauzer", Especie.CAO, "9.99", 3, {"sexo": Sexo.MACHO}),
    ("Beethoven", "SRD", Especie.CAO, "70.00", 3, {"sexo": Sexo.MACHO, "pelagem": Pelagem.DUPLO}),
    ("Mingau", "SRD", Especie.GATO, "4.00", 3, {"sexo": Sexo.MACHO, "pelagem": Pelagem.CURTO}),
    ("Nina", "Persa", Especie.GATO, "6.00", 3, {"sexo": Sexo.FEMEA}),
    ("Tobias", "Yorkshire Terrier", Especie.CAO, "3.00", 11, {"sexo": Sexo.MACHO}),  # 11 anos: vira IDOSO
    ("Rex", "Labrador Retriever", Especie.CAO, "30.00", 3, {"sexo": Sexo.MACHO, "agressivo": True}),
]


def _cnpj(raiz):
    """CNPJ fictício e determinístico: `raiz` (8 dígitos) + filial 0001 + os dois
    dígitos verificadores (módulo 11) — passa em qualquer validador."""
    base = raiz + "0001"

    def digito(numeros, pesos):
        resto = sum(int(n) * p for n, p in zip(numeros, pesos, strict=True)) % 11
        return "0" if resto < 2 else str(11 - resto)

    primeiro = digito(base, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    segundo = digito(base + primeiro, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return base + primeiro + segundo


def _anos_atras(anos):
    hoje = hoje_parede()
    try:
        return hoje.replace(year=hoje.year - anos)
    except ValueError:  # 29/02 num ano que não é bissexto
        return hoje.replace(year=hoje.year - anos, day=28)


class Command(BaseCommand):
    help = "Cria dados de demonstração para testar as telas da E3.5 (só com DEBUG=True)."

    def add_arguments(self, parser):
        parser.add_argument("--fixo", action="store_true", help="Base + empresas com fornecedor FIXO.")
        parser.add_argument("--movel", action="store_true", help="Base + empresas com fornecedor MÓVEL.")

    def handle(self, *args, **opcoes):
        if not settings.DEBUG:
            raise CommandError(
                "seed_demo só roda com DEBUG=True: cria usuários com senha conhecida e dados de mentira."
            )
        # Nenhuma flag e as duas juntas pedem a mesma coisa: tudo.
        tudo = opcoes["fixo"] == opcoes["movel"]
        senha = secrets.token_urlsafe(12)
        with transaction.atomic():
            self._semear(fixo=opcoes["fixo"] or tudo, movel=opcoes["movel"] or tudo)
            self._autoverificar()
            self._aplicar_senha(senha)
            linhas = self._linhas_da_tabela()
        self._imprimir(senha, linhas)

    # ─── O cenário ───

    def _semear(self, fixo, movel):
        banho = Servico.objects.get(slug="banho")
        base = self._base(banho)
        if movel:
            self._moveis_antigos(base)
            self._frota(base)
            self._banho_solo(base)
        if fixo:
            self._patinhas(base)
            self._amigo_fiel(base)
            self._banho_e_cia(base)
        # A Empresa mista entra inteira com qualquer flag.
        self._familia(base)

    def _base(self, banho):
        """Admin, tutor, ocupante, pets e endereços — entra sempre."""
        sao_bernardo = self._cidade("São Bernardo do Campo")
        santo_andre = self._cidade("Santo André")
        sao_caetano = self._cidade("São Caetano do Sul")

        tutor_user = self._usuario("tutor")
        self._usuario("admin", superusuario=True)
        # Sem senha: só existe para ocupar vagas (ver `_ocupar_vaga`).
        ocupante_user = self._usuario(OCUPANTE)

        tutor = self._cliente(tutor_user, "11999990001", [ENDERECO_DO_TUTOR, *OUTROS_ENDERECOS_DO_TUTOR])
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
        for nome, raca, especie, peso_kg, anos, campos in PETS_DO_TUTOR:
            self._pet(tutor, nome, raca, peso_kg, _anos_atras(anos), especie=especie, **campos)

        ocupante = self._cliente(ocupante_user, "11999990002", [ENDERECO_DO_OCUPANTE, ENDERECO_DO_OCUPANTE_EM_SCS])
        # Um pet por fornecedor que ele ocupa: o mesmo pet nos três teria reservas
        # sobrepostas amanhã (9h no Banho na Porta, 10h na Frota — SCS, 9h–13h no
        # Banho & Cia), um cenário impossível. Mesmo perfil (Shih Tzu, 6 kg), então
        # a mesma célula de preço e a mesma duração em qualquer um deles.
        return SimpleNamespace(
            banho=banho,
            sao_bernardo=sao_bernardo,
            santo_andre=santo_andre,
            sao_caetano=sao_caetano,
            ocupante=ocupante,
            pipoca=self._pet(ocupante, "Pipoca", "Shih Tzu", "6.00", datetime.date(2022, 3, 10)),
            lola=self._pet(ocupante, "Lola", "Shih Tzu", "6.00", datetime.date(2022, 6, 5)),
            cacau=self._pet(ocupante, "Cacau", "Shih Tzu", "6.00", datetime.date(2021, 11, 20)),
        )

    def _moveis_antigos(self, base):
        """Banho na Porta e Tosa Itinerante: EXATAMENTE como eram."""
        empresa_a = self._empresa("Banho na Porta Ltda (demo)", CNPJ_EMPRESA_A)
        empresa_b = self._empresa("Tosa Itinerante Ltda (demo)", CNPJ_EMPRESA_B)
        movel_1 = self._movel(empresa_a, "Banho na Porta (demo)", base.sao_bernardo)
        movel_2 = self._movel(empresa_b, "Tosa Itinerante (demo)", base.sao_bernardo)
        for apelido, placa in [("Van 1", "DEM1A01"), ("Van 2", "DEM1A02")]:
            self._van(movel_1, apelido, placa)
        self._van(movel_2, "Van 1", "DEM2B01")
        self._catalogar(movel_1, OFERTA_MOVEL_1)
        self._catalogar(movel_2, OFERTA_MOVEL_2)

        self._membro(self._usuario("dono"), empresa_a, Membro.Papel.DONO)
        self._membro(self._usuario("dono.tosa"), empresa_b, Membro.Papel.DONO)

        paradas = self._paradas(movel_1, base.sao_bernardo, PARADAS_DO_DIA)
        self._ocupar_vaga(movel_1, paradas[0], base, base.pipoca)

    def _frota(self, base):
        empresa = self._empresa("Frota Pet Móvel (demo)", _cnpj("99999901"))
        sbc = self._fornecedor(
            empresa,
            FROTA_SBC,
            Fornecedor.Tipo.MOVEL,
            {"cep": "09725-000", "logradouro": "Avenida Kennedy", "numero": "500"},
            politicas={"IDOSO": 15},  # AGRESSIVO fica `atende=False`: nasce assim (§4.9)
            duracao_vaga_minutos=120,
        )
        scs = self._fornecedor(
            empresa,
            FROTA_SCS,
            Fornecedor.Tipo.MOVEL,
            {"cep": "09520-000", "logradouro": "Rua Santo Antônio", "numero": "300"},
            duracao_vaga_minutos=120,
        )
        self._cobre(sbc, base.sao_bernardo, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        self._cobre(sbc, base.santo_andre, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        self._cobre(scs, base.sao_caetano, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        for numero in (1, 2, 3):
            self._van(sbc, f"Van {numero}", f"FRT1A0{numero}")
        for numero in (1, 2):
            self._van(scs, f"Van {numero}", f"FRT2B0{numero}")
        self._catalogo_completo(sbc, OFERTA_COMPLETA)
        self._catalogo_completo(scs, OFERTA_COMPLETA, gigante=False)

        # Paradas só em São Bernardo — de propósito, nenhuma em Santo André: a
        # Frota cobre SA e aparece na busca sem vaga aberta (§3.5.5.8).
        self._paradas(sbc, base.sao_bernardo, [(datetime.time(14), 3)])
        paradas_scs = self._paradas(scs, base.sao_caetano, [(datetime.time(10), 2)])
        self._ocupar_vaga(scs, paradas_scs[0], base, base.lola)

        self._membro(self._usuario("dono.frota"), empresa, Membro.Papel.DONO)
        self._membro(self._usuario("op.frota.scs"), empresa, Membro.Papel.OPERADOR, scs)

    def _banho_solo(self, base):
        empresa = self._empresa(BANHO_SOLO, _cnpj("99999902"))
        solo = self._fornecedor(
            empresa,
            BANHO_SOLO,
            Fornecedor.Tipo.MOVEL,
            {"cep": "09040-000", "logradouro": "Rua Oliveira Lima", "numero": "70"},
            duracao_vaga_minutos=60,
        )
        self._cobre(solo, base.santo_andre, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        self._van(solo, "Van 1", "SOL1A01")
        self._catalogo_completo(solo, OFERTA_BANHO_SOLO)
        self._paradas(solo, base.santo_andre, [(datetime.time(9), 1), (datetime.time(14), 1)])
        self._membro(self._usuario("dono.solo"), empresa, Membro.Papel.DONO)

    def _patinhas(self, base):
        empresa = self._empresa("Rede Patinhas (demo)", _cnpj("99999903"))
        sa = self._fornecedor(
            empresa,
            PATINHAS_SA,
            Fornecedor.Tipo.FIXO,
            {"cep": "09015-000", "logradouro": "Rua Coronel Oliveira Lima", "numero": "210"},
        )
        scs = self._fornecedor(
            empresa,
            PATINHAS_SCS,
            Fornecedor.Tipo.FIXO,
            {"cep": "09530-000", "logradouro": "Rua Baraldi", "numero": "45"},
        )
        for nome in ("Carla", "Pedro"):
            self._profissional(sa, nome, Profissional.Funcao.ATENDE)
        self._profissional(scs, "Lúcia", Profissional.Funcao.ATENDE)
        self._horario_da_loja(sa, datetime.time(9), datetime.time(18))
        self._horario_da_loja(scs, datetime.time(9), datetime.time(18))
        # Cão completo; gato gerado e depois desligado inteiro, preço preservado
        # ("parou de atender gato", §3.4.6). Santo André — SCS: matriz vazia.
        self._catalogo_completo(sa, OFERTA_COMPLETA, gato_nao_oferece=True)

        self._membro(self._usuario("dono.patinhas"), empresa, Membro.Papel.DONO)
        self._membro(self._usuario("dono.patinhas.sa"), empresa, Membro.Papel.DONO, sa)

    def _amigo_fiel(self, base):
        empresa = self._empresa(AMIGO_FIEL, _cnpj("99999904"))
        loja = self._fornecedor(
            empresa,
            AMIGO_FIEL,
            Fornecedor.Tipo.FIXO,
            {"cep": "09715-000", "logradouro": "Rua Jurubatuba", "numero": "800"},
            politicas={"IDOSO": 15, "AGRESSIVO": 30},
        )
        for nome in ("Amanda", "João"):
            self._profissional(loja, nome, Profissional.Funcao.ATENDE)
        meio_periodo = self._profissional(loja, "Maria", Profissional.Funcao.ATENDE)
        self._horario_da_loja(loja, datetime.time(9), datetime.time(18))
        # Regra própria vale SÓ ela (§10.8 D2): a Maria não atende depois das 13h.
        self._horario_da_loja(loja, datetime.time(9), datetime.time(13), profissional=meio_periodo)
        self._catalogo_completo(loja, OFERTA_COMPLETA)

        self._membro(self._usuario("dono.amigofiel"), empresa, Membro.Papel.DONO)
        self._membro(self._usuario("op.amigofiel"), empresa, Membro.Papel.OPERADOR)

    def _banho_e_cia(self, base):
        empresa = self._empresa(BANHO_E_CIA, _cnpj("99999905"))
        loja = self._fornecedor(
            empresa,
            BANHO_E_CIA,
            Fornecedor.Tipo.FIXO,
            {"cep": "09050-000", "logradouro": "Avenida Industrial", "numero": "1200"},
            deslocamento_medio_minutos=DESLOCAMENTO_MEDIO_MINUTOS,
            teto_tempo_fora_minutos=TETO_TEMPO_FORA_MINUTOS,
        )
        self._profissional(loja, "Tânia", Profissional.Funcao.ATENDE)
        self._profissional(loja, "Jorge", Profissional.Funcao.DIRIGE)
        self._veiculo(loja, "Kombi", "BEC1A01")
        self._horario_da_loja(loja, datetime.time(9), datetime.time(13))
        self._catalogo_completo(loja, OFERTA_COMPLETA, gato=False)
        # O serviço aceita a cidade como área de taxi dog; o §3.8.3 prevê bairros
        # (onda 2) — a linha em nível de cidade é uma extrapolação do seed.
        self._cobre(loja, base.santo_andre, AtendimentoRegiao.Tipo.TAXI_DOG)

        # Amanhã: reservas do ocupante até não sobrar horário. Os demais dias ficam livres.
        self._lotar_agenda_do_fixo(loja, hoje_parede() + datetime.timedelta(days=1), base, base.cacau)
        self._membro(self._usuario("dono.banhocia"), empresa, Membro.Papel.DONO)

    def _familia(self, base):
        empresa = self._empresa("Família Pet Serviços (demo)", _cnpj("99999906"))
        loja = self._fornecedor(
            empresa,
            FAMILIA_LOJA,
            Fornecedor.Tipo.FIXO,
            {"cep": "09540-000", "logradouro": "Rua Manoel Coelho", "numero": "600"},
            deslocamento_medio_minutos=DESLOCAMENTO_MEDIO_MINUTOS,
            teto_tempo_fora_minutos=TETO_TEMPO_FORA_MINUTOS,
        )
        van = self._fornecedor(
            empresa,
            FAMILIA_VAN,
            Fornecedor.Tipo.MOVEL,
            {"cep": "09730-000", "logradouro": "Rua Frei Gaspar", "numero": "150"},
            duracao_vaga_minutos=120,
        )
        for nome in ("Bia", "Caio"):
            self._profissional(loja, nome, Profissional.Funcao.ATENDE)
        self._profissional(loja, "Dênis", Profissional.Funcao.DIRIGE)
        self._veiculo(loja, "Kombi", "FAM1A01")
        self._horario_da_loja(loja, datetime.time(9), datetime.time(18))
        # Cão sem gigante e sem gato: São Caetano + pet gigante dá zero resultado.
        self._catalogo_completo(loja, OFERTA_COMPLETA, gato=False, gigante=False)

        self._cobre(van, base.sao_bernardo, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        for numero in (1, 2):
            self._van(van, f"Van {numero}", f"FAM2B0{numero}")
        self._catalogo_completo(van, OFERTA_COMPLETA)
        self._paradas(van, base.sao_bernardo, [(datetime.time(9), 2)])

        self._membro(self._usuario("dono.familia"), empresa, Membro.Papel.DONO)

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

    def _fornecedor(self, empresa, nome, tipo, endereco, politicas=None, **campos):
        """Fornecedor novo: endereço `{cep, logradouro, numero}`, região derivada do CEP.

        `politicas` (`{slug da condição: minutos a mais}`) liga a `PoliticaCondicao`
        do fornecedor — e SÓ quando o seed o cria nesta execução. Fornecedor que já
        existia não é tocado: as três linhas nascem com `atende=False` (§4.9), e
        "estado padrão" e "o dono revogou" são o mesmo valor, então o seed não tem
        como saber o que é dele e o que o dono mexeu."""
        fornecedor = Fornecedor.objects.filter(empresa=empresa, nome=nome).first()
        if fornecedor is None:
            fornecedor = Fornecedor(
                empresa=empresa,
                nome=nome,
                tipo=tipo,
                endereco_cep=endereco["cep"],
                endereco_logradouro=endereco["logradouro"],
                endereco_numero=endereco["numero"],
                endereco_bairro_texto="Centro",
                **campos,
            )
            derivar_regiao_do_endereco(fornecedor)
            fornecedor.full_clean()
            fornecedor.save()
            for slug, minutos in (politicas or {}).items():
                self._ligar_politica(fornecedor, slug, minutos)
        return fornecedor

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
        self._cobre(fornecedor, regiao, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        return fornecedor

    def _cobre(self, fornecedor, regiao, tipo):
        if not AtendimentoRegiao.objects.filter(fornecedor=fornecedor, regiao=regiao, tipo=tipo).exists():
            criar_atendimento_regiao(fornecedor, regiao, tipo)

    def _van(self, fornecedor, apelido, placa):
        if not Van.objects.filter(fornecedor=fornecedor, apelido=apelido).exists():
            criar_van(fornecedor, apelido, placa)

    def _veiculo(self, fornecedor, apelido, placa):
        if not fornecedor.veiculos.filter(apelido=apelido).exists():
            criar_veiculo(fornecedor, apelido, placa, capacidade_pets=4)

    def _profissional(self, fornecedor, nome, funcao):
        """Sem login (`user` nulo, §3.2) e sem serviço: é uma linha simples."""
        profissional, _ = Profissional.objects.get_or_create(
            fornecedor=fornecedor, nome=nome, defaults={"funcao": funcao}
        )
        return profissional

    def _horario_da_loja(self, fornecedor, inicio, fim, profissional=None):
        """Os 7 dias da semana. `profissional=None` é o horário da loja; com
        profissional, é a regra própria dele (§3.5.3, §10.8 D2)."""
        for dia_semana in range(7):
            existe = RegraDisponibilidade.objects.filter(
                fornecedor=fornecedor,
                profissional=profissional,
                dia_semana=dia_semana,
                hora_inicio=inicio,
                hora_fim=fim,
            ).exists()
            if not existe:
                criar_regra_disponibilidade(fornecedor, dia_semana, inicio, fim, profissional=profissional)

    def _ligar_politica(self, fornecedor, slug, minutos):
        """As três linhas nascem com o Fornecedor, `atende=False` (§4.9); esta liga
        uma. Só `_fornecedor` a chama, no fornecedor que acabou de criar."""
        politica = PoliticaCondicao.objects.get(fornecedor=fornecedor, condicao__slug=slug)
        politica.atende = True
        politica.acrescimo_minutos = minutos
        politica.full_clean()
        politica.save()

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

    def _catalogo_completo(self, fornecedor, oferta, *, gato=True, gigante=True, gato_nao_oferece=False):
        """A matriz inteira de cada serviço da `oferta`, por `gerar_matriz`, para
        cão e (se `gato`) gato. `gigante=False` tira o porte da declaração
        ("não atende gigante" = sem célula dele, §3.4.7). `gato_nao_oferece`
        grava as células de gato desligadas, com o preço preservado (§3.4.6).
        Célula que já existe não é tocada. O banho vem primeiro na `oferta`: ele
        é a âncora do corte de unhas."""
        especies = [Especie.CAO, Especie.GATO] if gato else [Especie.CAO]
        for slug, preco_centavos, duracao_minutos in oferta:
            servico = Servico.objects.get(slug=slug)
            item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
            existentes = {(str(e), str(p), str(pe)) for e, p, pe in item.precos.values_list("especie", "porte", "pelagem")}
            novas = []
            for especie in especies:
                if especie == Especie.GATO and slug in SEM_GATO:
                    continue
                portes = [p for p in PORTES_POR_ESPECIE[especie] if gigante or p != Porte.GIGANTE]
                for celula in gerar_matriz(
                    item,
                    especie,
                    preco_centavos,
                    duracao_minutos,
                    PrecoServico.Modo.COBRADO,
                    multiplicadores_porte=MULTIPLICADORES_PORTE[especie],
                    multiplicadores_pelagem=MULTIPLICADORES_PELAGEM[especie],
                    portes_atendidos=portes,
                ):
                    if (str(especie), str(celula.porte), str(celula.pelagem)) in existentes:
                        continue
                    if especie == Especie.CAO and celula.pelagem not in PELAGENS_DO_SERVICO.get(slug, set(Pelagem)):
                        continue
                    if especie == Especie.GATO and gato_nao_oferece:
                        celula.modo = PrecoServico.Modo.NAO_OFERECE
                    elif slug == "corte-unhas" and celula.porte in PORTES_COM_UNHAS_INCLUSAS:
                        celula.modo = PrecoServico.Modo.INCLUSO
                    novas.append(celula)
            PrecoServico.objects.bulk_create(novas)
            if slug == "corte-unhas" and item.incluido_em_id is None:
                definir_ancora(item, Servico.objects.get(slug="banho"))

    def _membro(self, usuario, empresa, papel, fornecedor=None):
        """`fornecedor` nulo = todas as unidades da empresa (§3.1)."""
        if not Membro.objects.filter(user=usuario, empresa=empresa).exists():
            membro = Membro(user=usuario, empresa=empresa, papel=papel, fornecedor=fornecedor)
            membro.full_clean()
            membro.save()

    def _usuario(self, apelido, superusuario=False):
        """Cria a conta SEM senha utilizável; quem dá a senha é `_aplicar_senha`,
        uma vez, para todos os logins. O `ocupante` nunca a recebe."""
        if apelido != OCUPANTE and apelido not in LOGINS:
            raise ValueError(f"'{apelido}' não está em LOGINS — a tabela final e a senha o esqueceriam.")
        email = f"{apelido}@{DOMINIO}"
        Usuario = get_user_model()
        usuario = Usuario.objects.filter(username=email).first()
        if usuario is None:
            if superusuario:
                usuario = Usuario.objects.create_superuser(username=email, email=email, password=None)
            else:
                usuario = Usuario.objects.create_user(username=email, email=email, password=None)
        return usuario

    def _cliente(self, usuario, telefone, enderecos):
        cliente, _ = PerfilCliente.objects.get_or_create(user=usuario, defaults={"telefone": telefone})
        for endereco in enderecos:
            if not cliente.enderecos.filter(cep=endereco["cep"].replace("-", ""), numero=endereco["numero"]).exists():
                criar_endereco(cliente, **endereco)
        return cliente

    def _pet(self, cliente, nome, raca, peso_kg, data_nascimento, especie=Especie.CAO, **campos):
        pet = Pet.objects.filter(cliente=cliente, nome=nome).first()
        if pet is None:
            pet = criar_pet(
                cliente=cliente,
                nome=nome,
                especie=especie,
                raca=Raca.objects.get(nome=raca, especie=especie),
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

    def _paradas(self, fornecedor, regiao, grade):
        """As paradas dos próximos `DIAS_A_FRENTE` dias, por `declarar_parada`
        (lock e teto de vans). `grade` é a lista de `(horário, vagas)` de todo
        dia. Devolve as do primeiro dia, na ordem da grade."""
        hoje = hoje_parede()
        primeiro_dia = []
        for dias in range(1, DIAS_A_FRENTE + 1):
            for horario, vagas in grade:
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

    def _ocupar_vaga(self, fornecedor, parada, base, pet):
        """Uma vaga da parada vai para a reserva do ocupante com o `pet` dele, e a
        busca tem de pular para a próxima ("próxima vaga"). Reserva de outro
        cliente, para o tutor da demonstração não nascer com uma que ele não fez.
        Fica em `AGUARDANDO_PAGAMENTO`, como toda reserva sem pagamento, e conta
        como ativa. O endereço é o do ocupante na cidade da parada."""
        if parada.agendamentos.filter(status__in=STATUS_ATIVOS).exists():
            return
        criar_reserva(
            base.ocupante,
            fornecedor,
            [ItemMovel(pet=pet, parada=parada, servicos=[base.banho])],
            endereco=base.ocupante.enderecos.get(regiao=parada.regiao),
        )

    def _lotar_agenda_do_fixo(self, fornecedor, dia, base, pet):
        """Reservas do ocupante com o `pet` dele, uma atrás da outra, até a loja
        não ter mais horário livre em `dia` — o mesmo mecanismo da vaga do móvel
        (reserva comum, sem pagamento). A duração é a que a reserva vai compor."""
        duracao = compor_atendimento(fornecedor, pet, [base.banho], dia).duracao_minutos
        for _ in range(LIMITE_DE_RESERVAS_DO_OCUPANTE):
            livres = horarios_livres_fixo(fornecedor, dia, duracao)
            if not livres:
                return
            criar_reserva(
                base.ocupante,
                fornecedor,
                [ItemFixo(pet=pet, inicio=livres[0].inicio, servicos=[base.banho])],
            )
        raise CommandError(
            f"'{fornecedor.nome}' ainda tinha horário livre em {dia:%d/%m} depois de "
            f"{LIMITE_DE_RESERVAS_DO_OCUPANTE} reservas — o laço não converge."
        )

    # ─── O que o cenário não pode violar ───

    def _autoverificar(self):
        """Falha barulhenta: junta tudo o que está errado e levanta uma vez. Roda
        dentro da transação, então o `CommandError` desfaz a carga inteira. Confere
        o banco todo, não só o que esta execução criou."""
        falhas = []
        for fornecedor in Fornecedor.objects.filter(vans__isnull=False, veiculos__isnull=False).distinct():
            falhas.append(f"'{fornecedor.nome}' tem Van e Veiculo ao mesmo tempo (§3.9.2).")
        for fornecedor in Fornecedor.objects.filter(tipo=Fornecedor.Tipo.MOVEL, veiculos__isnull=False).distinct():
            falhas.append(f"'{fornecedor.nome}' é MOVEL e tem Veiculo (§3.9.2).")
        for fornecedor in Fornecedor.objects.filter(tipo=Fornecedor.Tipo.FIXO, vans__isnull=False).distinct():
            falhas.append(f"'{fornecedor.nome}' é FIXO e tem Van (§3.9.2).")
        motoristas = Agendamento.objects.filter(profissional__funcao=Profissional.Funcao.DIRIGE).count()
        if motoristas:
            falhas.append(f"{motoristas} agendamento(s) com profissional DIRIGE — motorista não é recurso (§3.2).")
        for fornecedor in Fornecedor.objects.filter(nome=PATINHAS_SCS):
            celulas = PrecoServico.objects.filter(item_catalogo__fornecedor=fornecedor).count()
            if celulas:
                falhas.append(f"'{fornecedor.nome}' devia ter a matriz vazia e tem {celulas} célula(s).")
        # O teto, pela mesma regra do produto (`conferir_teto`), parada a parada.
        # Preço ≤ 0 não é conferido aqui: o CHECK `preco_servico_preco_positivo` o
        # impede no banco, e a invariante mora num lugar só (§4.19).
        for parada in ParadaMovel.objects.filter(ativa=True, data__gte=hoje_parede()).select_related("fornecedor"):
            try:
                # Chamada direta, sem o lock do Fornecedor que o docstring pede: aqui só lê, dentro do atomic, num comando de dev.
                conferir_teto(parada.fornecedor, parada)
            except TetoDeVansEstourado as erro:
                falhas.append(f"'{parada.fornecedor.nome}' estoura o teto de vans em {parada}: {erro}")
        if falhas:
            raise CommandError("Autoverificação falhou — a carga foi desfeita:\n" + "\n".join(f"  • {f}" for f in falhas))

    # ─── Senha e saída ───

    def _aplicar_senha(self, senha):
        """A mesma senha em todo login do cenário que exista no banco — inclusive
        os de uma carga anterior que a flag desta execução não recriou."""
        for apelido in LOGINS:
            usuario = get_user_model().objects.filter(username=f"{apelido}@{DOMINIO}").first()
            if usuario is not None:
                usuario.set_password(senha)
                usuario.save(update_fields=["password"])

    def _linhas_da_tabela(self):
        """`(login, papel, empresa · unidade, cai em)` — a mesma ordem de despacho
        de `nucleo.views.inicio`: vínculo com empresa, depois cliente, depois equipe."""
        linhas = []
        for apelido in LOGINS:
            email = f"{apelido}@{DOMINIO}"
            usuario = get_user_model().objects.filter(username=email).first()
            if usuario is None:
                continue
            membro = Membro.objects.select_related("empresa", "fornecedor").filter(user=usuario).first()
            if membro is not None:
                unidade = membro.fornecedor.nome if membro.fornecedor else "todas as unidades"
                linhas.append((email, membro.papel, f"{membro.empresa.razao_social} · {unidade}", reverse("agenda_do_dia")))
            elif PerfilCliente.objects.filter(user=usuario).exists():
                linhas.append((email, "Tutor", "—", reverse("busca")))
            else:
                linhas.append((email, "Superusuário", "—", reverse("admin:index")))
        return linhas

    def _imprimir(self, senha, linhas):
        self.stdout.write(self.style.SUCCESS("\nDados de demonstração prontos. Entre em /entrar/ com:\n"))
        self.stdout.write(f"  Senha (a mesma para todos os logins): {senha}\n")
        self.stdout.write(f"  {'LOGIN':<34}  {'PAPEL':<12}  {'EMPRESA · UNIDADE':<62}  CAI EM")
        for login, papel, unidade, cai_em in linhas:
            self.stdout.write(f"  {login:<34}  {papel:<12}  {unidade:<62}  {cai_em}")
        self.stdout.write(
            self.style.WARNING("\nA senha muda a cada execução — a mais recente é a que vale. Não use fora do desenvolvimento.")
        )
