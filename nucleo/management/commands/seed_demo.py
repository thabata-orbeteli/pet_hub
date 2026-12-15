"""Dados de demonstração para olhar as telas da E3.5 no navegador (E3.x6, §17.8),
com o cenário completo de fornecedores FIXO e MÓVEL (27/10/2026).

Ferramenta de desenvolvimento e do ambiente de demonstração: RECUSA rodar em
produção e contra qualquer banco que `SEED_DEMO_BANCO` não nomeie (T-005, A11 —
o portão é `_portao`, a primeira linha, antes de qualquer acesso ao banco) e é
IDEMPOTENTE — cada peça é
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
garante que o que sai no terminal sempre entra. Nenhuma senha no código. O
`admin` é a exceção (T-005): tem senha própria, impressa à parte, porque a da
tabela vai para quem testa a demonstração.

Flags: sem flag (ou `--fixo --movel`) = tudo; `--fixo` e `--movel` pedem só um
dos lados. A base (admin, tutor, ocupante, pets, endereços) e a Empresa mista
(Família Pet) entram sempre. Flag nunca apaga nada.

`--teste` (T-004, 16/11/2026) é OUTRO cenário, sozinho: o do teste não oficial
do MVP (architecture.md §6, 15/11) — Studio Pet Móvel, um Pet Shop fixo
inventado e tutores fictícios em volume, com reservas nos próximos dias. Não
se mistura com `--fixo`/`--movel`; o admin é o único login em comum.

No fim, `_autoverificar` confere o que o cenário não pode violar e levanta
`CommandError` — dentro da transação, então a carga inteira é desfeita.
"""

import datetime
import math
import secrets
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Q
from django.urls import reverse

from agendamentos.models import STATUS_ATIVOS, Agendamento, AtorTipo, ParadaMovel, RegraDisponibilidade
from agendamentos.services.disponibilidade import criar_regra_disponibilidade, horarios_livres_fixo
from agendamentos.services.parada_movel import TetoDeVansEstourado, conferir_teto, declarar_parada
from agendamentos.services.pet_que_faleceu import informar_falecimento
from agendamentos.services.reserva import ItemFixo, ItemMovel, criar_reserva
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import PrecoETempo, compor_atendimento, definir_ancora, gerar_matriz
from contas.acesso import PERMISSAO_CUSTOS_DA_PLATAFORMA
from contas.models import Membro, PerfilCliente
from financeiro.models import CategoriaCustoPlataforma, CustoPlataforma
from financeiro.services.custos_plataforma import DadosDoCustoPlataforma
from financeiro.services.custos_plataforma import criar as criar_custo_da_plataforma
from financeiro.services.custos_plataforma import editar_mensal as editar_mensal_da_plataforma
from financeiro.services.meses import mes_atual, somar_meses
from contas.services import DadosDoEndereco, criar_endereco, salvar_endereco
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, PoliticaCondicao, Profissional, Van
from fornecedores.cadastro import EnderecoDaLoja
from fornecedores.chave_pix import TipoDeChave
from fornecedores.mudancas import pedir_troca_de_chave_pix, pedir_troca_de_endereco
from fornecedores.services import (
    aprovar,
    criar_atendimento_regiao,
    enviar_para_analise,
    pausar,
    recusar,
    criar_van,
    criar_veiculo,
    definir_coordenada,
    derivar_regiao_do_endereco,
)
from nucleo.tempo import hoje_parede, instante_local
from pets.models import PELAGENS_POR_ESPECIE, PORTES_POR_ESPECIE, Especie, Pelagem, Pet, Porte, Raca, Sexo
from pets.services import criar_pet
from regioes.cep import Motivo, Preenchimento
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
    "dono.vizinhanca",
    "dono.pertinho",
    "admin",
]
OCUPANTE = "ocupante"

# CNPJs dos dois móveis antigos: dígito verificador inválido de propósito — nunca
# colidem com uma empresa real que alguém cadastre depois no mesmo banco. Ficam
# como estão. As empresas novas usam `_cnpj`, com dígito verificador válido.
CNPJ_EMPRESA_A = "99999999000101"
CNPJ_EMPRESA_B = "99999999000102"
# T-069: `Empresa.cnpj` passou a conferir o dígito no `full_clean`. Estes dois
# passam sem a conferência do CNPJ (`_empresa`), só eles — trocá-los duplicaria
# as empresas de todo banco de dev que já os tem.
CNPJS_LEGADOS = {CNPJ_EMPRESA_A, CNPJ_EMPRESA_B}

# T-069 — o motivo que o fornecedor recusado vê (§17.11.19 A7).
MOTIVO_DA_RECUSA_DO_SEED = "O CNPJ não bate com a razão social informada. Corrija e envie de novo."

# Nomes dos fornecedores novos — também a chave natural de cada um.
FROTA_SBC = "Frota — SBC"
FROTA_SCS = "Frota — SCS"
BANHO_SOLO = "Banho Solo (demo)"
PATINHAS_SA = "Patinhas — SA"
# T-063: o pet do tutor que faleceu — no Histórico de Minha conta.
NOME_DO_PET_QUE_FALECEU = "Pingo"
PATINHAS_SCS = "Patinhas — SCS"
AMIGO_FIEL = "Pet Shop Amigo Fiel (demo)"
BANHO_E_CIA = "Banho & Cia (demo)"
# T-071 — as mudanças pendentes do cenário de desenvolvimento (`_mudancas_pendentes`).
CHAVE_PIX_NOVA_DO_SEED = "financeiro@amigofiel.test"
ENDERECO_NOVO_DO_SEED = EnderecoDaLoja(
    cep="09040-000", logradouro="Rua das Figueiras", numero="300", complemento="", bairro_texto="Jardim"
)
FAMILIA_LOJA = "Família — loja"
FAMILIA_VAN = "Família — van"
# Área por bairro (09/12/2026): o Pet Móvel que declara só alguns bairros numa
# cidade e a cidade inteira em outra (T-082, `modelagem-dados.md` §3.8.3), e o Pet
# Shop com taxi dog em só alguns bairros — os outros sempre cobrem a cidade toda.
VIZINHANCA = "Vizinhança Pet Móvel (demo)"
PERTINHO = "Pet Shop Pertinho (demo)"
BAIRROS_DA_VIZINHANCA_EM_SA = ["Vila Bastos", "Vila Assunção", "Campestre"]
BAIRROS_DO_TAXI_DOG_DO_PERTINHO = ["Vila Bastos", "Campestre"]
PRECO_TAXI_DOG_PERTINHO_CENTAVOS = 2500

# T-038 — a coordenada de cada Pet Shop do seed, pelo CEP da loja (só dígitos, como
# `endereco_cep` é gravado): a dona a digita na aprovação (T-072); até lá, o seed
# preenche. Aproximadas, só para a distância da busca (T-039) dar números
# diferentes entre as lojas. Como texto, do jeito que a dona digita. Pet Móvel não
# tem coordenada (§17.11.19 A9).
COORDENADA_DA_LOJA_POR_CEP = {
    "09015000": ("-23,654500", "-46,532000"),  # Santo André — Patinhas SA
    "09030000": ("-23,661000", "-46,529000"),  # Santo André — Bom Pelo
    "09040200": ("-23,665500", "-46,540000"),  # Santo André — Pertinho
    "09050000": ("-23,670000", "-46,525000"),  # Santo André — Banho & Cia
    "09530000": ("-23,623000", "-46,556000"),  # São Caetano — Patinhas SCS
    "09540000": ("-23,630000", "-46,565000"),  # São Caetano — Família loja
    "09715000": ("-23,700000", "-46,556000"),  # São Bernardo — Amigo Fiel
    "09725000": ("-23,708000", "-46,550000"),  # São Bernardo — rascunho e recusado
}

# As duas células de cão pedidas dos móveis antigos: pequeno de pelagem longa
# (Shih Tzu) e médio de pelagem dupla (Spitz). Como strings — o que sai do banco
# é `str`, e o que sai de `_matriz_da_receita` é o membro do enum.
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
# e duração (min) da célula de fator 1 — cão MINI de pelo CURTO. Os fatores
# abaixo são a RECEITA da demonstração, não o cadastro do dono (que é por porte,
# sem multiplicador, §5.6): `_matriz_da_receita` os converte, célula a célula,
# na entrada de `gerar_matriz`, e os cenários calibrados não mudam.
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
# T-011 — a declaração: o Banho & Cia cobra, o Bom Pelo inclui, para a demo mostrar
# os dois estados (§4.9). Como o resto de `_fornecedor`, só vale na criação: banco
# de demo semeado antes da T-011 declara pelo Admin (`claude/testar-telas.md`).
PRECO_TAXI_DOG_CENTAVOS = 4000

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
# Dois endereços do tutor em Santo André com o bairro escolhido na lista (§3.8.1),
# sem ViaCEP: o mesmo resultado em qualquer máquina. Vila Bastos está na área da
# Vizinhança e do taxi dog do Pertinho; Utinga não está em nenhuma das duas.
# (apelido, cep, logradouro, número, bairro)
ENDERECOS_DO_TUTOR_EM_BAIRRO = [
    ("Apê Vila Bastos", "09040-150", "Rua das Figueiras", "210", "Vila Bastos"),
    ("Sítio Utinga", "09220-100", "Rua dos Coqueiros", "35", "Utinga"),
]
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

# ─── O cenário do teste do MVP (`--teste`, T-004) ───

STUDIO = "Studio Pet Móvel"
# O fixo é inventado — o "(demo)" diz isso na tela; o Studio é o parceiro do teste.
BOM_PELO = "Pet Shop Bom Pelo (demo)"
LOGINS_DA_EQUIPE_DO_TESTE = ["dono.studio", "op.studio", "dono.bompelo", "op.bompelo", "mot.bompelo"]

# Vaga de 60 min (decisão de 16/11): a próxima parada começa quando a anterior
# termina, então 3 vagas por parada nunca passam das 3 vans (§3.5.5.6). A última
# começa uma hora antes de fechar: seg–sex 8h–17h, sáb 8h–15h, domingo nada.
DURACAO_VAGA_STUDIO = 60
VAGAS_POR_PARADA_STUDIO = 3
_HORAS_DIA_UTIL = [(datetime.time(hora), VAGAS_POR_PARADA_STUDIO) for hora in range(8, 17)]
GRADE_DO_STUDIO = {
    **dict.fromkeys(range(5), _HORAS_DIA_UTIL),
    5: [(datetime.time(hora), VAGAS_POR_PARADA_STUDIO) for hora in range(8, 15)],
}
# Os 8 serviços do Studio. Tabela própria, calibrada para a vaga de 60: o banho
# cabe em todo porte (gigante de pelo duplo: 20 × 2 × 1,2 = 48 → 50); banho +
# tosa na tesoura cabe no pequeno de pelo longo (25 + 30 → 60) e não no médio
# (30 + 35 → 90, regra B).
OFERTA_STUDIO = [
    ("banho", 5000, 20),
    ("tosa-higienica", 2500, 10),
    ("tosa-maquina", 6000, 20),
    ("tosa-tesoura", 8000, 25),
    ("trimming", 9000, 25),
    ("stripping", 11000, 25),
    ("corte-unhas", 1500, 5),
    ("limpeza-ouvido", 1500, 5),
]
MULTIPLICADORES_STUDIO = (
    {
        Especie.CAO: {Porte.MINI: 1, Porte.PEQUENO: 1.1, Porte.MEDIO: 1.3, Porte.GRANDE: 1.6, Porte.GIGANTE: 2},
        Especie.GATO: {Porte.PEQUENO: 1, Porte.MEDIO: 1.1, Porte.GRANDE: 1.2},
    },
    {
        Especie.CAO: {
            Pelagem.CURTO: 1,
            Pelagem.DUPLO: 1.2,
            Pelagem.LONGO: 1.1,
            Pelagem.ENCARACOLADO: 1.2,
            Pelagem.DURO: 1.1,
        },
        Especie.GATO: {Pelagem.CURTO: 1, Pelagem.LONGO: 1.2},
    },
)
# Reservas do teste. Cada dia da janela escolhe os pets pela DATA (ordinal), não
# pela distância de hoje: rodar num dia seguinte refaz a mesma escolha para os
# dias que já estavam na janela, e a checagem "esse pet já tem agendamento ali
# nesse dia" a pula.
HORAS_DAS_RESERVAS_DO_STUDIO = [8, 10, 13, 15]
HORAS_DAS_RESERVAS_DO_FIXO = [8, 10, 13, 15]
# Toda quarta, a parada das 11h do Studio enche: uma reserva com 2 pets da Ana e
# uma do Bruno (3 de 3). Toda quinta, o João leva os dois ao Bom Pelo juntos.
DIA_DA_LOTADA, HORA_DA_LOTADA = 2, 11
DIA_DOS_DOIS_NO_FIXO, HORA_DOS_DOIS_NO_FIXO = 3, 11

# (apelido, grupo, pets). O grupo diz onde o pet reserva — STUDIO ou FIXO —, e os
# dois grupos não se cruzam: nenhum pet fica em dois lugares no mesmo dia.
# Pet: (nome, raça, espécie, peso, anos, campos).
TUTORES_DO_TESTE = [
    ("ana", "STUDIO", [
        ("Paçoca", "Shih Tzu", Especie.CAO, "7.00", 4, {"sexo": Sexo.FEMEA}),
        ("Biscoito", "Maltês", Especie.CAO, "3.00", 2, {"sexo": Sexo.MACHO}),
    ]),
    ("bruno", "STUDIO", [
        ("Luna", "Golden Retriever", Especie.CAO, "30.00", 5, {"sexo": Sexo.FEMEA}),
    ]),
    ("carla", "STUDIO", [
        ("Bolt", "Border Collie", Especie.CAO, "18.00", 3, {"sexo": Sexo.MACHO}),
        ("Mia", "Siamês", Especie.GATO, "4.50", 6, {"sexo": Sexo.FEMEA}),
    ]),
    ("diego", "STUDIO", [
        ("Max", "Labrador Retriever", Especie.CAO, "32.00", 4, {"sexo": Sexo.MACHO}),
        ("Fred", "Pug", Especie.CAO, "8.00", 3, {"sexo": Sexo.MACHO}),
        ("Nala", "Persa", Especie.GATO, "5.00", 2, {"sexo": Sexo.FEMEA}),
    ]),
    ("elisa", "STUDIO", [
        ("Duque", "SRD", Especie.CAO, "48.00", 4, {"sexo": Sexo.MACHO, "pelagem": Pelagem.DUPLO}),
    ]),
    ("fabio", "STUDIO", [
        ("Pituca", "Yorkshire Terrier", Especie.CAO, "2.50", 12, {"sexo": Sexo.FEMEA}),  # IDOSO
        ("Theo", "Lhasa Apso", Especie.CAO, "6.00", 3, {"sexo": Sexo.MACHO}),
    ]),
    ("gabi", "FIXO", [
        ("Amora", "Poodle", Especie.CAO, "6.00", 3, {"sexo": Sexo.FEMEA}),
        ("Kiara", "Schnauzer", Especie.CAO, "8.00", 5, {"sexo": Sexo.FEMEA}),
    ]),
    ("heitor", "FIXO", [
        ("Zeus", "Rottweiler", Especie.CAO, "46.00", 4, {"sexo": Sexo.MACHO, "agressivo": True}),
    ]),
    ("iara", "FIXO", [
        ("Lola", "Cocker Spaniel", Especie.CAO, "13.00", 6, {"sexo": Sexo.FEMEA}),
        ("Simba", "SRD", Especie.GATO, "6.00", 3, {"sexo": Sexo.MACHO, "pelagem": Pelagem.CURTO}),
    ]),
    ("joao", "FIXO", [
        ("Bento", "Bulldog Francês", Especie.CAO, "11.00", 3, {"sexo": Sexo.MACHO}),
        ("Cookie", "Bichon Frisé", Especie.CAO, "5.00", 2, {"sexo": Sexo.MACHO}),
    ]),
    ("karina", "FIXO", [
        ("Belinha", "Dachshund", Especie.CAO, "7.00", 11, {"sexo": Sexo.FEMEA}),  # IDOSO
        ("Chica", "Chihuahua", Especie.CAO, "2.00", 4, {"sexo": Sexo.FEMEA}),
    ]),
    ("lucas", "FIXO", [
        ("Apolo", "Husky Siberiano", Especie.CAO, "24.00", 3, {"sexo": Sexo.MACHO}),
        ("Jade", "Spitz Alemão (Lulu da Pomerânia)", Especie.CAO, "3.50", 2, {"sexo": Sexo.FEMEA}),
    ]),
]
# Todo tutor do teste mora em Santo André (onde o Studio abre vaga); alguns têm
# também um endereço em São Bernardo ou São Caetano, para a busca por outra cidade.
TUTORES_COM_ENDERECO_EM_SBC = {"bruno", "gabi", "lucas"}
TUTORES_COM_ENDERECO_EM_SCS = {"diego", "iara"}
LOGINS_DO_TESTE = [*LOGINS_DA_EQUIPE_DO_TESTE, *(f"tutor.{apelido}" for apelido, _, _ in TUTORES_DO_TESTE)]

# Toda conta que recebe a senha da execução: os dois cenários. Na ordem da tabela final.
TODOS_OS_LOGINS = [*(login for login in LOGINS if login != "admin"), *LOGINS_DO_TESTE, "admin"]


def _cnpj_formatado(cnpj):
    """`12345678000190` → `12.345.678/0001-90` — a chave Pix do tipo CNPJ como o
    dono a digitaria; o campo guarda o texto como foi cadastrado."""
    return f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"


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


def _girar(itens, dia):
    """`itens` começando na posição que a DATA escolhe: o mesmo dia dá sempre a
    mesma ordem, qualquer que seja o dia em que o comando roda."""
    if not itens:
        return []
    inicio = dia.toordinal() % len(itens)
    return itens[inicio:] + itens[:inicio]


def _enderecos_na_cidade(cliente, cidade):
    """Os endereços do cliente na cidade ou num bairro dela. Fora do pytest o
    `criar_endereco` consulta o ViaCEP, e o endereço pode nascer no bairro
    (§3.8.1, revisão de 24/11 — T-009); o cenário não supõe a cidade. A regra
    "ela ou um bairro filho" ganha lugar único em `regioes` na T-010 (G47)."""
    return cliente.enderecos.filter(Q(regiao=cidade) | Q(regiao__pai=cidade))


def _anos_atras(anos):
    hoje = hoje_parede()
    try:
        return hoje.replace(year=hoje.year - anos)
    except ValueError:  # 29/02 num ano que não é bissexto
        return hoje.replace(year=hoje.year - anos, day=28)


def _portao():
    """T-005 (A11): o seed cria usuários com senha conhecida e um superusuário,
    então só roda (1) fora de produção e (2) contra o banco que `SEED_DEMO_BANCO`
    nomeia — `<host>/<banco>`, conferido contra a conexão. Trocar o
    `DATABASE_URL` para outro banco não leva a liberação junto. O DEBUG não
    entra: a demonstração roda com ele desligado.

    (3) O banco não pode ter conta fora de `@pethub.test` — a única leitura do
    portão, antes de qualquer escrita. A variável sozinha não pega quem copia a
    string do branch errado e tira a liberação dessa mesma string (revisão de
    segurança da T-005); um banco com conta de gente de verdade é o sinal que
    sobra. Por isso o branch da demonstração nasce vazio (`claude/testar-telas.md`)."""
    if settings.AMBIENTE == "producao":
        raise CommandError(
            "seed_demo nunca roda em produção (PETHUB_AMBIENTE=producao, ou ausente): "
            "cria usuários com senha conhecida e dados de mentira."
        )
    dados = connection.settings_dict
    conectado = f"{dados['HOST']}/{dados['NAME']}"
    if not settings.SEED_DEMO_BANCO:
        raise CommandError(
            "seed_demo exige SEED_DEMO_BANCO=<host>/<banco>, nomeando o banco em que vai escrever "
            f"(o conectado agora é {conectado})."
        )
    if settings.SEED_DEMO_BANCO != conectado:
        raise CommandError(
            f"SEED_DEMO_BANCO libera {settings.SEED_DEMO_BANCO}, mas o DATABASE_URL aponta para outro banco: "
            f"{conectado}. Nada foi criado."
        )
    de_verdade = get_user_model().objects.exclude(username__endswith=f"@{DOMINIO}").count()
    if de_verdade:
        raise CommandError(
            f"O banco {conectado} tem {de_verdade} conta(s) fora de @{DOMINIO} — não é banco de "
            "demonstração. Nada foi criado."
        )



def _preco_da_receita(preco_centavos):
    """Para cima, na dezena de centavos. `round()` primeiro: `3000 × 1.1` é
    `3300.0000000000005` em ponto flutuante e não pode subir para 3310."""
    centavos = round(preco_centavos)
    resto = centavos % 10
    return centavos if resto == 0 else centavos + (10 - resto)


def _duracao_da_receita(duracao_minutos):
    """Múltiplo de 5 mais próximo (empate sobe), com piso de 5 (C4)."""
    return max(5, int(5 * math.floor(duracao_minutos / 5 + 0.5)))


def _matriz_da_receita(item, especie, preco_centavos, duracao_minutos, *, fatores_porte, fatores_pelagem, portes):
    """A demonstração foi calibrada com fatores (o banho que cabe ou não na vaga,
    os preços que os testes do seed conferem). O cadastro do dono é outro: preço
    e tempo por porte, sem multiplicador (`gerar_matriz`, §5.6). Para não
    recalibrar os cenários, a receita vira a entrada do gerador UMA PELAGEM POR
    VEZ — o preço e o tempo de cada porte já com o fator da pelagem, sem
    acréscimo —, e o bloqueio da plataforma (§5.7) continua decidido por ele.
    Só para o seed: fator é receita da demonstração, nunca dado (§3.4.4)."""
    celulas = []
    for pelagem in PELAGENS_POR_ESPECIE[especie]:
        # O fator é o produto porte × pelagem ANTES de multiplicar a base — a
        # mesma ordem de sempre, para o ponto flutuante cair igual na dezena e
        # no meio-termo dos 5 min.
        fatores = {porte: fatores_porte.get(porte, 1) * fatores_pelagem.get(pelagem, 1) for porte in portes}
        por_porte = {
            porte: PrecoETempo(_preco_da_receita(preco_centavos * fator), _duracao_da_receita(duracao_minutos * fator))
            for porte, fator in fatores.items()
        }
        geradas = gerar_matriz(item, especie, PrecoServico.Modo.COBRADO, por_porte, {}, cobra_por_pelagem=False)
        celulas.extend(celula for celula in geradas if celula.pelagem == pelagem)
    ordem_porte = {porte: i for i, porte in enumerate(PORTES_POR_ESPECIE[especie])}
    ordem_pelagem = {pelagem: i for i, pelagem in enumerate(PELAGENS_POR_ESPECIE[especie])}
    return sorted(celulas, key=lambda c: (ordem_porte[c.porte], ordem_pelagem[c.pelagem]))

class Command(BaseCommand):
    help = (
        "Cria dados de demonstração para testar as telas (fora de produção, e só com "
        "SEED_DEMO_BANCO nomeando o banco conectado)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--fixo", action="store_true", help="Base + empresas com fornecedor FIXO.")
        parser.add_argument("--movel", action="store_true", help="Base + empresas com fornecedor MÓVEL.")
        parser.add_argument(
            "--teste",
            action="store_true",
            help="Só o cenário do teste do MVP: Studio Pet Móvel, Pet Shop fixo e tutores em volume.",
        )

    def handle(self, *args, **opcoes):
        _portao()
        if opcoes["teste"] and (opcoes["fixo"] or opcoes["movel"]):
            raise CommandError("--teste é um cenário próprio: não se combina com --fixo nem --movel.")
        # Nenhuma flag e as duas juntas pedem a mesma coisa: tudo.
        tudo = opcoes["fixo"] == opcoes["movel"]
        senha = secrets.token_urlsafe(12)
        senha_do_admin = secrets.token_urlsafe(16)
        with transaction.atomic():
            if opcoes["teste"]:
                self._teste_mvp()
            else:
                self._semear(fixo=opcoes["fixo"] or tudo, movel=opcoes["movel"] or tudo)
            self._completar_deslocamento_dos_moveis()
            self._completar_contato_e_pix()
            self._completar_coordenada_dos_pet_shops()
            self._mudancas_pendentes()
            self._permissao_de_custos_ao_admin()
            self._autoverificar()
            self._aplicar_senha(senha, senha_do_admin)
            linhas = self._linhas_da_tabela()
        self._imprimir(senha, senha_do_admin, linhas)

    # ─── O cenário ───

    def _semear(self, fixo, movel):
        banho = Servico.objects.get(slug="banho")
        base = self._base(banho)
        if movel:
            self._moveis_antigos(base)
            self._frota(base)
            self._banho_solo(base)
            self._vizinhanca(base)
        if fixo:
            self._patinhas(base)
            self._amigo_fiel(base)
            self._banho_e_cia(base)
            self._pertinho(base)
        # A Empresa mista entra inteira com qualquer flag.
        self._familia(base)
        # Um fornecedor em cada status do autocadastro (T-069) — também com qualquer flag.
        self._status_do_autocadastro(base)
        # O pet do tutor que faleceu (T-063) — com qualquer flag; a reserva cancelada
        # que fica no histórico, só onde há Pet Shop.
        self._pet_que_faleceu(base, Fornecedor.objects.filter(nome=PATINHAS_SA).first() if fixo else None)
        # Os custos da plataforma (T-074) — com qualquer flag; nunca no `--teste`.
        self._custos_da_plataforma()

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
        for apelido, cep, logradouro, numero, bairro in ENDERECOS_DO_TUTOR_EM_BAIRRO:
            self._endereco_no_bairro(tutor, santo_andre, apelido, cep, logradouro, numero, bairro)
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
            tutor=tutor,
            sao_bernardo=sao_bernardo,
            santo_andre=santo_andre,
            sao_caetano=sao_caetano,
            ocupante=ocupante,
            pipoca=self._pet(ocupante, "Pipoca", "Shih Tzu", "6.00", datetime.date(2022, 3, 10)),
            lola=self._pet(ocupante, "Lola", "Shih Tzu", "6.00", datetime.date(2022, 6, 5)),
            cacau=self._pet(ocupante, "Cacau", "Shih Tzu", "6.00", datetime.date(2021, 11, 20)),
        )

    def _pet_que_faleceu(self, base, loja):
        """T-063 (`docs/arch/modelagem-dados.md` §3.3): o Pingo, do `tutor`, no
        *"Histórico"* de Minha conta, com *"Desfazer"*. Com o Patinhas no banco, ele
        ganha antes uma reserva depois de amanhã, que o falecimento cancela pela porta
        de verdade (origem CLIENTE, sem custo) — é o histórico em Meus agendamentos.
        Idempotente: já no Histórico, nada muda; quem o trouxe de volta pela tela
        (Desfazer) o vê ir de novo para o Histórico na próxima carga."""
        pet = self._pet(base.tutor, NOME_DO_PET_QUE_FALECEU, "Shih Tzu", "6.00", _anos_atras(9), sexo=Sexo.MACHO)
        if pet.falecido_em is not None:
            return
        if loja is not None:
            dia = hoje_parede() + datetime.timedelta(days=2)
            self._reservar_no_fixo(loja, SimpleNamespace(cliente=base.tutor), [pet], dia, 15, [base.banho])
        informar_falecimento(pet, ator_user=base.tutor.user, ator_tipo=AtorTipo.CLIENTE)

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
            self._profissional(sa, nome, atende=True)
        self._profissional(scs, "Lúcia", atende=True)
        self._horario_da_loja(sa, datetime.time(9), datetime.time(18))
        self._horario_da_loja(scs, datetime.time(9), datetime.time(18))
        # Cão completo; gato gerado e depois desligado inteiro, preço preservado
        # ("parou de atender gato", §3.4.6). SCS: matriz vazia — aprovada e sem
        # catálogo, fica fora da busca (§17.11.19 A6, T-069).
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
            self._profissional(loja, nome, atende=True)
        meio_periodo = self._profissional(loja, "Maria", atende=True)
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
            taxi_dog_modo=Fornecedor.TaxiDogModo.COM_TAXA,
            taxi_dog_preco_centavos=PRECO_TAXI_DOG_CENTAVOS,
        )
        self._profissional(loja, "Tânia", atende=True)
        self._profissional(loja, "Jorge", dirige=True)
        self._veiculo(loja, "Kombi", "BEC1A01")
        self._horario_da_loja(loja, datetime.time(9), datetime.time(13))
        self._catalogo_completo(loja, OFERTA_COMPLETA, gato=False)
        self._taxi_dog_em_todos_os_bairros(loja, base.santo_andre)

        # Amanhã: reservas do ocupante até não sobrar horário. Os demais dias ficam livres.
        self._lotar_agenda_do_fixo(loja, hoje_parede() + datetime.timedelta(days=1), base, base.cacau)
        self._membro(self._usuario("dono.banhocia"), empresa, Membro.Papel.DONO)

    def _status_do_autocadastro(self, base):
        """T-069 (09/12/2026, Thábata — sem montar nada no Admin): um fornecedor em
        cada status que não é `APROVADO`, um de cada tipo onde couber. Nenhum
        aparece na busca nem recebe reserva. O `PAUSADO` é um móvel completo
        (cobre São Bernardo e tem catálogo): é o que provaria, se aparecesse, que
        a pausa não tirou da busca. Os status chegam pelo serviço (`mudar_status`),
        nunca escritos à mão — a recusa e a pausa deixam o histórico, com o
        `admin` como ator. Só na criação: rodar de novo não mexe no que a equipe
        mudou depois."""
        admin = self._usuario("admin", superusuario=True)
        loja = {"cep": "09725-000", "logradouro": "Rua Jurubatuba", "numero": "50"}

        rascunho = self._empresa("Rascunho Pet Shop Ltda (demo)", _cnpj("99999911"))
        if not Fornecedor.objects.filter(empresa=rascunho).exists():
            self._fornecedor(rascunho, "Rascunho Pet Shop (demo)", Fornecedor.Tipo.FIXO, loja, status=Fornecedor.Status.RASCUNHO)

        em_analise = self._empresa("Em Análise Pet Móvel Ltda (demo)", _cnpj("99999912"))
        if not Fornecedor.objects.filter(empresa=em_analise).exists():
            movel = self._movel(em_analise, "Em Análise Pet Móvel (demo)", base.sao_bernardo, status=Fornecedor.Status.RASCUNHO)
            enviar_para_analise(movel)

        recusado = self._empresa("Recusado Banho e Tosa Ltda (demo)", _cnpj("99999913"))
        if not Fornecedor.objects.filter(empresa=recusado).exists():
            fixo = self._fornecedor(recusado, "Recusado Banho e Tosa (demo)", Fornecedor.Tipo.FIXO, loja, status=Fornecedor.Status.RASCUNHO)
            enviar_para_analise(fixo)
            recusar(fixo, admin, MOTIVO_DA_RECUSA_DO_SEED)

        pausado = self._empresa("Pausado Pet Móvel Ltda (demo)", _cnpj("99999914"))
        if not Fornecedor.objects.filter(empresa=pausado).exists():
            movel = self._movel(pausado, "Pausado Pet Móvel (demo)", base.sao_bernardo, status=Fornecedor.Status.RASCUNHO)
            self._catalogar(movel, OFERTA_MOVEL_1)
            enviar_para_analise(movel)
            # Aprovar exige chave Pix (A33, T-072): a do CNPJ, como no `_completar_contato_e_pix`.
            if not pausado.chave_pix:
                pausado.chave_pix = _cnpj_formatado(pausado.cnpj)
                pausado.save(update_fields=["chave_pix", "atualizado_em"])
            aprovar(movel, admin)
            pausar(movel, admin, "Pausado a pedido do dono (demo).")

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
            self._profissional(loja, nome, atende=True)
        self._profissional(loja, "Dênis", dirige=True)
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

    def _vizinhanca(self, base):
        """Pet Móvel de área mista (T-082): em Santo André só três bairros, em São
        Caetano a cidade inteira. A vaga continua por cidade — abre só em Santo
        André; em São Caetano aparece sem próxima vaga (§3.5.5.8)."""
        empresa = self._empresa("Vizinhança Pet Móvel Ltda (demo)", _cnpj("99999909"))
        movel = self._fornecedor(
            empresa,
            VIZINHANCA,
            Fornecedor.Tipo.MOVEL,
            {"cep": "09040-100", "logradouro": "Rua das Figueiras", "numero": "50"},
            duracao_vaga_minutos=120,
        )
        for bairro in self._bairros(base.santo_andre, BAIRROS_DA_VIZINHANCA_EM_SA):
            self._cobre(movel, bairro, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        self._cobre(movel, base.sao_caetano, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        self._van(movel, "Van 1", "VIZ1A01")
        self._catalogo_completo(movel, OFERTA_COMPLETA)
        self._paradas(movel, base.santo_andre, [(datetime.time(10), 1), (datetime.time(15), 1)])
        self._membro(self._usuario("dono.vizinhanca"), empresa, Membro.Papel.DONO)

    def _pertinho(self, base):
        """Pet Shop com taxi dog (com taxa) em só dois bairros de Santo André — os
        outros fixos com taxi dog cobrem a cidade toda."""
        empresa = self._empresa(PERTINHO, _cnpj("99999910"))
        loja = self._fornecedor(
            empresa,
            PERTINHO,
            Fornecedor.Tipo.FIXO,
            {"cep": "09040-200", "logradouro": "Rua das Goiabeiras", "numero": "15"},
            deslocamento_medio_minutos=DESLOCAMENTO_MEDIO_MINUTOS,
            teto_tempo_fora_minutos=TETO_TEMPO_FORA_MINUTOS,
            taxi_dog_modo=Fornecedor.TaxiDogModo.COM_TAXA,
            taxi_dog_preco_centavos=PRECO_TAXI_DOG_PERTINHO_CENTAVOS,
        )
        self._profissional(loja, "Rita", atende=True)
        self._profissional(loja, "Beto", dirige=True)
        self._veiculo(loja, "Fiorino", "PRT1A01")
        self._horario_da_loja(loja, datetime.time(9), datetime.time(18), dias=range(6))  # seg a sáb
        self._catalogo_completo(loja, OFERTA_COMPLETA)
        for bairro in self._bairros(base.santo_andre, BAIRROS_DO_TAXI_DOG_DO_PERTINHO):
            self._cobre(loja, bairro, AtendimentoRegiao.Tipo.TAXI_DOG)
        self._membro(self._usuario("dono.pertinho"), empresa, Membro.Papel.DONO)

    # ─── O cenário do teste do MVP (`--teste`) ───

    def _teste_mvp(self):
        """Studio Pet Móvel + Pet Shop Bom Pelo + os tutores do teste, com
        reservas feitas por eles nos próximos `DIAS_A_FRENTE` dias. Nada do
        cenário de dev entra, nem o tutor e o ocupante: só o admin é comum."""
        sao_bernardo = self._cidade("São Bernardo do Campo")
        santo_andre = self._cidade("Santo André")
        sao_caetano = self._cidade("São Caetano do Sul")
        self._usuario("admin", superusuario=True)

        studio = self._studio(santo_andre, [sao_bernardo, santo_andre, sao_caetano])
        loja = self._bom_pelo(santo_andre)
        tutores = self._tutores_do_teste(santo_andre)

        hoje = hoje_parede()
        servicos = SimpleNamespace(
            banho=Servico.objects.get(slug="banho"),
            higienica=Servico.objects.get(slug="tosa-higienica"),
        )
        for dias in range(1, DIAS_A_FRENTE + 1):
            dia = hoje + datetime.timedelta(days=dias)
            self._reservas_do_studio(studio, santo_andre, tutores, dia, servicos)
            self._reservas_do_fixo(loja, tutores, dia, servicos)

    def _studio(self, santo_andre, cidades):
        empresa = self._empresa("Studio Pet Móvel (demo)", _cnpj("99999907"))
        studio = self._fornecedor(
            empresa,
            STUDIO,
            Fornecedor.Tipo.MOVEL,
            {"cep": "09060-000", "logradouro": "Rua das Paineiras", "numero": "77"},
            politicas={"IDOSO": 10},
            duracao_vaga_minutos=DURACAO_VAGA_STUDIO,
        )
        for cidade in cidades:
            self._cobre(studio, cidade, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        for numero in (1, 2, 3):
            self._van(studio, f"Van {numero}", f"STU1A0{numero}")
        self._catalogo_completo(studio, OFERTA_STUDIO, multiplicadores=MULTIPLICADORES_STUDIO)
        # Cobre as três cidades, abre vaga só em Santo André: em SBC e SCS o
        # Studio aparece na busca sem próxima vaga (§3.5.5.8).
        self._paradas(studio, santo_andre, GRADE_DO_STUDIO)

        self._membro(self._usuario("dono.studio"), empresa, Membro.Papel.DONO)
        # A equipe da van entra como OPERADOR da unidade (§6, 15/11) — o
        # Profissional continua sem login (step 2, 8.3).
        self._membro(self._usuario("op.studio"), empresa, Membro.Papel.OPERADOR, studio)
        return studio

    def _bom_pelo(self, santo_andre):
        empresa = self._empresa(BOM_PELO, _cnpj("99999908"))
        loja = self._fornecedor(
            empresa,
            BOM_PELO,
            Fornecedor.Tipo.FIXO,
            {"cep": "09030-000", "logradouro": "Rua dos Jasmins", "numero": "350"},
            politicas={"IDOSO": 15, "AGRESSIVO": 30},
            deslocamento_medio_minutos=DESLOCAMENTO_MEDIO_MINUTOS,
            teto_tempo_fora_minutos=TETO_TEMPO_FORA_MINUTOS,
            taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO,
        )
        # G134 (T-091): o Paulo atende E dirige — a pessoa que testa a trava "não
        # está num banho e numa viagem no mesmo horário". Escolhido como motorista
        # numa viagem em que tem banho, a montagem recusa e diz o horário; com uma
        # viagem dele montada, a grade do tutor tira o Paulo daquela janela. A
        # ordem de cadastro fica a de sempre (o primeiro livre é por id, §10.8 D1).
        for nome in ("Renata", "Paulo", "Sônia"):
            self._profissional(loja, nome, atende=True, dirige=nome == "Paulo")
        self._profissional(loja, "Valdir", dirige=True)
        self._veiculo(loja, "Fiorino", "BOM1A01")
        self._horario_da_loja(loja, datetime.time(8), datetime.time(18), dias=range(6))  # seg a sáb
        self._catalogo_completo(loja, OFERTA_COMPLETA)
        self._taxi_dog_em_todos_os_bairros(loja, santo_andre)

        self._membro(self._usuario("dono.bompelo"), empresa, Membro.Papel.DONO)
        # Banhista e motorista: OPERADOR da loja, cada um com o seu login (§6, 15/11).
        self._membro(self._usuario("op.bompelo"), empresa, Membro.Papel.OPERADOR, loja)
        self._membro(self._usuario("mot.bompelo"), empresa, Membro.Papel.OPERADOR, loja)
        return loja

    def _tutores_do_teste(self, santo_andre):
        """`{apelido: SimpleNamespace(cliente, grupo, pets, endereco_sa)}`, na
        ordem de `TUTORES_DO_TESTE`. Endereço em Santo André para todos; CEPs
        09010-000, 09015-000… dentro da faixa curada da cidade."""
        tutores = {}
        for indice, (apelido, grupo, pets) in enumerate(TUTORES_DO_TESTE):
            enderecos = [
                {
                    "cep": f"090{10 + 5 * indice:02d}-000",
                    "logradouro": "Rua das Figueiras",
                    "numero": str(100 + 10 * indice),
                    "bairro_texto": "Centro",
                    "apelido": "Casa",
                    "padrao": True,
                }
            ]
            if apelido in TUTORES_COM_ENDERECO_EM_SBC:
                enderecos.append(
                    {"cep": "09720-000", "logradouro": "Rua Jurubatuba", "numero": str(200 + indice), "apelido": "Trabalho"}
                )
            if apelido in TUTORES_COM_ENDERECO_EM_SCS:
                enderecos.append(
                    {"cep": "09520-100", "logradouro": "Rua Baraldi", "numero": str(300 + indice), "apelido": "Trabalho"}
                )
            cliente = self._cliente(self._usuario(f"tutor.{apelido}"), f"119888800{indice:02d}", enderecos)
            tutores[apelido] = SimpleNamespace(
                cliente=cliente,
                grupo=grupo,
                pets=[
                    self._pet(cliente, nome, raca, peso_kg, _anos_atras(anos), especie=especie, **campos)
                    for nome, raca, especie, peso_kg, anos, campos in pets
                ],
                endereco_sa=_enderecos_na_cidade(cliente, santo_andre).order_by("id").first(),
            )
        return tutores

    def _reservas_do_studio(self, studio, santo_andre, tutores, dia, servicos):
        """Um dia do Studio: às quartas, a parada das 11h lotada; nas outras
        horas de `HORAS_DAS_RESERVAS_DO_STUDIO` que tiverem parada, um pet do
        grupo STUDIO em cada, escolhido pela data. Só o banho — cabe em todo porte."""
        paradas = {
            p.horario_inicio.hour: p
            for p in ParadaMovel.objects.filter(fornecedor=studio, regiao=santo_andre, data=dia, ativa=True)
        }
        if not paradas:
            return  # domingo
        ana, bruno = tutores["ana"], tutores["bruno"]
        reservados = []
        if dia.weekday() == DIA_DA_LOTADA and HORA_DA_LOTADA in paradas:
            lotada = paradas[HORA_DA_LOTADA]
            self._reservar_no_studio(studio, lotada, ana, ana.pets[:2], servicos)
            self._reservar_no_studio(studio, lotada, bruno, bruno.pets[:1], servicos)
            reservados = [*ana.pets[:2], *bruno.pets[:1]]

        horas = [hora for hora in HORAS_DAS_RESERVAS_DO_STUDIO if hora in paradas]
        candidatos = [(t, pet) for t in tutores.values() if t.grupo == "STUDIO" for pet in t.pets if pet not in reservados]
        for hora, (tutor, pet) in zip(horas, _girar(candidatos, dia), strict=False):
            self._reservar_no_studio(studio, paradas[hora], tutor, [pet], servicos)

    def _reservar_no_studio(self, studio, parada, tutor, pets, servicos):
        """Uma reserva do `tutor` na `parada`, um item por pet — pulada se algum
        dos pets já tem agendamento no Studio nesse dia (idempotência) ou se a
        parada não tem vaga para todos (alguém reservou pela tela)."""
        if any(self._ja_agendado(pet, studio, parada.data) for pet in pets):
            return
        if parada.agendamentos.filter(status__in=STATUS_ATIVOS).count() + len(pets) > parada.vagas:
            return
        criar_reserva(
            tutor.cliente,
            studio,
            [ItemMovel(pet=pet, parada=parada, servicos=[servicos.banho]) for pet in pets],
            endereco=tutor.endereco_sa,
        )

    def _reservas_do_fixo(self, loja, tutores, dia, servicos):
        """Um dia do Bom Pelo: às quintas, o João leva os dois pets juntos às
        11h; nas horas de `HORAS_DAS_RESERVAS_DO_FIXO`, um pet do grupo FIXO
        cada, escolhido pela data, no primeiro horário livre a partir dela.
        Banho, e um sim um não com a tosa higiênica."""
        if dia.weekday() not in loja.regras_disponibilidade.values_list("dia_semana", flat=True):
            return  # domingo: loja fechada
        joao = tutores["joao"]
        reservados = []
        if dia.weekday() == DIA_DOS_DOIS_NO_FIXO:
            self._reservar_no_fixo(loja, joao, joao.pets, dia, HORA_DOS_DOIS_NO_FIXO, [servicos.banho])
            reservados = list(joao.pets)

        candidatos = [(t, pet) for t in tutores.values() if t.grupo == "FIXO" for pet in t.pets if pet not in reservados]
        for indice, (hora, (tutor, pet)) in enumerate(
            zip(HORAS_DAS_RESERVAS_DO_FIXO, _girar(candidatos, dia), strict=False)
        ):
            carrinho = [servicos.banho] if indice % 2 == 0 else [servicos.banho, servicos.higienica]
            self._reservar_no_fixo(loja, tutor, [pet], dia, hora, carrinho)

    def _reservar_no_fixo(self, loja, tutor, pets, dia, hora, carrinho):
        """Os `pets` juntos no primeiro horário livre a partir de `hora`, com
        um profissional livre para cada — pulada se algum já tem agendamento na
        loja nesse dia (idempotência) ou se não sobrou horário."""
        if any(self._ja_agendado(pet, loja, dia) for pet in pets):
            return
        duracao = max(compor_atendimento(loja, pet, carrinho, dia).duracao_minutos for pet in pets)
        a_partir = instante_local(dia, datetime.time(hora))
        livre = next(
            (
                h
                for h in horarios_livres_fixo(loja, dia, duracao)
                if h.inicio >= a_partir and len(h.profissionais) >= len(pets)
            ),
            None,
        )
        if livre is None:
            return
        # O plano (T-060): um profissional livre por pet, na ordem de cadastro.
        # Livre pela MAIOR duração é livre pela de cada pet.
        criar_reserva(
            tutor.cliente,
            loja,
            [
                ItemFixo(pet=pet, inicio=livre.inicio, servicos=carrinho, profissional=profissional)
                for pet, profissional in zip(pets, livre.profissionais[: len(pets)], strict=True)
            ],
        )

    def _ja_agendado(self, pet, fornecedor, dia):
        """Qualquer agendamento do pet no fornecedor naquele dia, em qualquer
        status: reserva que um tutor cancelou pela tela não volta na próxima carga."""
        return Agendamento.objects.filter(
            pet=pet,
            reserva__fornecedor=fornecedor,
            inicio__gte=instante_local(dia, datetime.time.min),
            inicio__lt=instante_local(dia + datetime.timedelta(days=1), datetime.time.min),
        ).exists()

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
            empresa.full_clean(exclude=["cnpj"] if cnpj in CNPJS_LEGADOS else None)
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
            # T-069: o fornecedor nasce `RASCUNHO`; o do seed já vem aprovado,
            # salvo os do cenário de status (`_status_do_autocadastro`).
            campos.setdefault("status", Fornecedor.Status.APROVADO)
            if tipo == Fornecedor.Tipo.MOVEL:
                # Obrigatório no móvel desde a T-026 (`clean()`, §3.5.4.5).
                campos.setdefault("deslocamento_medio_minutos", DESLOCAMENTO_MEDIO_MINUTOS)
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

    def _movel(self, empresa, nome, regiao, status=Fornecedor.Status.APROVADO):
        fornecedor = Fornecedor.objects.filter(empresa=empresa, nome=nome).first()
        if fornecedor is None:
            fornecedor = Fornecedor(
                empresa=empresa,
                nome=nome,
                tipo=Fornecedor.Tipo.MOVEL,
                status=status,
                endereco_cep="09710-000",
                endereco_logradouro="Rua Marechal Deodoro",
                endereco_numero="100",
                endereco_bairro_texto="Centro",
                duracao_vaga_minutos=120,
                # Obrigatório no móvel desde a T-026 (`clean()`, §3.5.4.5).
                deslocamento_medio_minutos=DESLOCAMENTO_MEDIO_MINUTOS,
            )
            derivar_regiao_do_endereco(fornecedor)
            fornecedor.full_clean()
            fornecedor.save()
        self._cobre(fornecedor, regiao, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
        return fornecedor

    def _completar_deslocamento_dos_moveis(self):
        """O móvel também tem deslocamento médio (decisão de 14/11, §3.5.4.5):
        é o tempo entre um cliente e o outro, e sem ele a medição de "trânsito"
        nunca confirma. Roda no banco inteiro, em qualquer cenário — um banco de
        dev de antes da T-004 tem os móveis do outro cenário sem o campo. Só
        preenche o que está nulo; valor que o dono declarou não é tocado."""
        Fornecedor.objects.filter(tipo=Fornecedor.Tipo.MOVEL, deslocamento_medio_minutos__isnull=True).update(
            deslocamento_medio_minutos=DESLOCAMENTO_MEDIO_MINUTOS
        )

    def _completar_contato_e_pix(self):
        """T-013 — o checkout precisa da chave Pix da `Empresa` (§3.9.1) e a reserva
        cancelada, do telefone de contato do `Fornecedor`: todo fornecedor do seed tem
        os dois, em qualquer cenário. Como `_completar_deslocamento_dos_moveis`, roda
        no banco inteiro e só preenche o que está vazio — o que o dono declarou não é
        tocado. A chave é o próprio CNPJ (o titular da chave é o CNPJ, §3.9.1) e o
        telefone, um fixo fictício por unidade (`(11) 4000-0NNN`)."""
        for empresa in Empresa.objects.filter(Q(chave_pix__isnull=True) | Q(chave_pix="")):
            empresa.chave_pix = _cnpj_formatado(empresa.cnpj)
            empresa.save(update_fields=["chave_pix", "atualizado_em"])
        for fornecedor in Fornecedor.objects.filter(telefone_contato="").order_by("id"):
            fornecedor.telefone_contato = f"114000{fornecedor.pk % 10000:04d}"
            fornecedor.save(update_fields=["telefone_contato", "atualizado_em"])

    def _mudancas_pendentes(self):
        """T-071 (09/12/2026, Thábata — dados de teste sem montar nada no Admin): no
        cenário de desenvolvimento, o Amigo Fiel pede uma chave Pix nova e o Banho &
        Cia, um endereço novo da loja — os dois esperando a dona aprovar (§17.11.19
        C16). Passam pelo serviço do dono (`fornecedores.mudancas`), nunca escritos à
        mão. Só quando nunca houve: rodar de novo não refaz o pedido que a equipe já
        aprovou ou recusou, nem o que o dono cancelou depois — o que já tem decisão no
        histórico fica como está."""
        for nome, pedir in (
            (AMIGO_FIEL, self._pedir_chave_nova),
            (BANHO_E_CIA, self._pedir_endereco_novo),
        ):
            fornecedor = Fornecedor.objects.filter(nome=nome, status=Fornecedor.Status.APROVADO).select_related("empresa").first()
            if fornecedor is None or fornecedor.acoes_administrativas.filter(mudanca__isnull=False).exists():
                continue
            pedir(fornecedor)

    def _pedir_chave_nova(self, fornecedor):
        if fornecedor.empresa.chave_pix_nova is None:
            pedir_troca_de_chave_pix(fornecedor.empresa, TipoDeChave.EMAIL, CHAVE_PIX_NOVA_DO_SEED, confirmou=True)

    def _pedir_endereco_novo(self, fornecedor):
        if fornecedor.endereco_novo_cep is None:
            pedir_troca_de_endereco(fornecedor, ENDERECO_NOVO_DO_SEED)

    def _completar_coordenada_dos_pet_shops(self):
        """T-038 — todo Pet Shop do seed tem a coordenada da loja, que a dona
        digitaria na aprovação (§17.11.19 A9): a busca (T-039) mede o km dela. Como
        `_completar_contato_e_pix`, roda no banco inteiro e só preenche o que está
        vazio, e pelo mesmo serviço da tela (`definir_coordenada`). CEP fora da
        tabela (loja criada à mão) fica sem — o seed não inventa onde ela está."""
        for fornecedor in Fornecedor.objects.filter(
            tipo=Fornecedor.Tipo.FIXO, endereco_latitude__isnull=True
        ).order_by("id"):
            coordenada = COORDENADA_DA_LOJA_POR_CEP.get(fornecedor.endereco_cep)
            if coordenada is not None:
                definir_coordenada(fornecedor, *coordenada)

    def _cobre(self, fornecedor, regiao, tipo):
        if not AtendimentoRegiao.objects.filter(fornecedor=fornecedor, regiao=regiao, tipo=tipo).exists():
            criar_atendimento_regiao(fornecedor, regiao, tipo)

    def _taxi_dog_em_todos_os_bairros(self, fornecedor, cidade):
        bairros = Regiao.objects.filter(pai=cidade, tipo=Regiao.Tipo.BAIRRO, ativa=True)
        if not bairros:
            raise CommandError(f"{cidade.nome} sem bairro curado — o banco está sem as migrations de regiões.")
        for bairro in bairros:
            self._cobre(fornecedor, bairro, AtendimentoRegiao.Tipo.TAXI_DOG)

    def _bairros(self, cidade, nomes):
        """Os `BAIRRO` ativos de `cidade` com esses nomes, na ordem pedida. Nome que
        a curadoria não tem é erro do cenário, não silêncio (§4.23)."""
        bairros = {
            b.nome: b
            for b in Regiao.objects.filter(pai=cidade, tipo=Regiao.Tipo.BAIRRO, ativa=True, nome__in=nomes)
        }
        faltam = [nome for nome in nomes if nome not in bairros]
        if faltam:
            raise CommandError(f"{cidade.nome} sem os bairros {faltam} — o banco está sem as migrations de regiões.")
        return [bairros[nome] for nome in nomes]

    def _van(self, fornecedor, apelido, placa):
        if not Van.objects.filter(fornecedor=fornecedor, apelido=apelido).exists():
            criar_van(fornecedor, apelido, placa)

    def _veiculo(self, fornecedor, apelido, placa):
        if not fornecedor.veiculos.filter(apelido=apelido).exists():
            criar_veiculo(fornecedor, apelido, placa, capacidade_pets=4)

    def _profissional(self, fornecedor, nome, *, atende=False, dirige=False):
        """Sem login (`user` nulo, §3.2) e sem serviço: é uma linha simples. Já
        existindo, ganha a função do cenário que ainda não tem — só acrescenta
        (G134): a carga nunca tira de alguém uma função que tem compromisso."""
        profissional, criado = Profissional.objects.get_or_create(
            fornecedor=fornecedor, nome=nome, defaults={"atende": atende, "dirige": dirige}
        )
        if not criado and ((atende and not profissional.atende) or (dirige and not profissional.dirige)):
            profissional.atende = profissional.atende or atende
            profissional.dirige = profissional.dirige or dirige
            profissional.save(update_fields=["atende", "dirige", "atualizado_em"])
        return profissional

    def _horario_da_loja(self, fornecedor, inicio, fim, profissional=None, dias=range(7)):
        """`dias` da semana (0 = segunda; padrão, todos). `profissional=None` é o
        horário da loja; com profissional, é a regra própria dele (§3.5.3, §10.8 D2)."""
        for dia_semana in dias:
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
        """Um `ItemCatalogo` por serviço e, dele, só as `CELULAS` — `_matriz_da_receita`
        gera a espécie inteira, e a demonstração quer duas células, não vinte.
        Célula que já existe não é tocada: o dono pode ter reajustado o preço."""
        for slug, preco_centavos, duracao_minutos in oferta:
            servico = Servico.objects.get(slug=slug)
            item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
            geradas = {
                (str(celula.porte), str(celula.pelagem)): celula
                for celula in _matriz_da_receita(
                    item,
                    Especie.CAO,
                    preco_centavos,
                    duracao_minutos,
                    fatores_porte={Porte.MEDIO: 1.25},
                    fatores_pelagem={},
                    portes=[Porte.PEQUENO, Porte.MEDIO],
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

    def _catalogo_completo(
        self,
        fornecedor,
        oferta,
        *,
        gato=True,
        gigante=True,
        gato_nao_oferece=False,
        multiplicadores=(MULTIPLICADORES_PORTE, MULTIPLICADORES_PELAGEM),
    ):
        """A matriz inteira de cada serviço da `oferta`, por `_matriz_da_receita`, para
        cão e (se `gato`) gato. `gigante=False` tira o porte da declaração
        ("não atende gigante" = sem célula dele, §3.4.7). `gato_nao_oferece`
        grava as células de gato desligadas, com o preço preservado (§3.4.6).
        `multiplicadores` é o par (porte, pelagem) por espécie — o Studio tem o
        dele, calibrado para a vaga de 60 min.
        Célula que já existe não é tocada. O banho vem primeiro na `oferta`: ele
        é a âncora do corte de unhas."""
        multiplicadores_porte, multiplicadores_pelagem = multiplicadores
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
                for celula in _matriz_da_receita(
                    item,
                    especie,
                    preco_centavos,
                    duracao_minutos,
                    fatores_porte=multiplicadores_porte[especie],
                    fatores_pelagem=multiplicadores_pelagem[especie],
                    portes=portes,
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

    def _permissao_de_custos_ao_admin(self):
        """T-074: o `admin` faz o papel da dona — a permissão "ver custos da
        plataforma" é dada a ele, à pessoa (o superusuário não a herda). Nos dois
        cenários: no `--teste`, a aba aparece vazia."""
        admin = get_user_model().objects.get(username=f"admin@{DOMINIO}")
        app_label, codename = PERMISSAO_CUSTOS_DA_PLATAFORMA
        admin.user_permissions.add(Permission.objects.get(content_type__app_label=app_label, codename=codename))

    def _custos_da_plataforma(self):
        """T-074 (P22): um custo por categoria, para a aba "Custos" ter o que mostrar —
        o servidor que repete desde três meses atrás e mudou de valor no mês passado, um
        serviço que repete, o advogado e o INPI deste mês. Idempotente pela descrição;
        lançados pelo serviço, já confirmados (o passado pede confirmação)."""
        atual = mes_atual()
        mensais = [
            ("Render · servidor e banco", CategoriaCustoPlataforma.INFRAESTRUTURA, 3900, somar_meses(atual, -3)),
            ("Claude", CategoriaCustoPlataforma.SERVICOS, 10300, somar_meses(atual, -2)),
        ]
        avulsos = [
            ("Advogado · termos de uso e privacidade", CategoriaCustoPlataforma.JURIDICO, 150000, atual),
            ("INPI · pedido de registro da marca", CategoriaCustoPlataforma.MARCA, 14200, atual),
        ]
        for descricao, categoria, valor, mes in [*mensais, *avulsos]:
            if CustoPlataforma.objects.filter(descricao=descricao).exists():
                continue
            frequencia = "MENSAL" if (descricao, categoria, valor, mes) in mensais else "AVULSO"
            custo = criar_custo_da_plataforma(
                DadosDoCustoPlataforma(descricao, valor, frequencia, mes, categoria), confirmado=True
            )
            if descricao.startswith("Render"):
                # A fatura em dólar que mudou: R$ 39 até o mês retrasado, R$ 42 desde o passado.
                editar_mensal_da_plataforma(
                    custo,
                    DadosDoCustoPlataforma(descricao, 4200, None, somar_meses(atual, -1), categoria),
                    confirmado=True,
                )

    def _membro(self, usuario, empresa, papel, fornecedor=None):
        """`fornecedor` nulo = todas as unidades da empresa (§3.1)."""
        if not Membro.objects.filter(user=usuario, empresa=empresa).exists():
            membro = Membro(user=usuario, empresa=empresa, papel=papel, fornecedor=fornecedor)
            membro.full_clean()
            membro.save()

    def _usuario(self, apelido, superusuario=False):
        """Cria a conta SEM senha utilizável; quem dá a senha é `_aplicar_senha`,
        uma vez, para todos os logins. O `ocupante` nunca a recebe."""
        if apelido != OCUPANTE and apelido not in TODOS_OS_LOGINS:
            raise ValueError(f"'{apelido}' não está em TODOS_OS_LOGINS — a tabela final e a senha o esqueceriam.")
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

    def _endereco_no_bairro(self, cliente, cidade, apelido, cep, logradouro, numero, bairro):
        """O endereço com o bairro escolhido na lista, pela porta do formulário
        (`salvar_endereco`). O preenchimento é o do ViaCEP fora do ar — a faixa dá a
        cidade e o tutor escolhe o bairro (§3.8.1) —, montado aqui para o seed não
        sair para a rede e cair no mesmo bairro em toda máquina."""
        if cliente.enderecos.filter(cep=cep.replace("-", ""), numero=numero).exists():
            return
        [escolhido] = self._bairros(cidade, [bairro])
        preenchimento = Preenchimento(
            cep=cep.replace("-", ""), motivo=Motivo.INDISPONIVEL, cidade=cidade, regiao=cidade
        )
        dados = DadosDoEndereco(numero=numero, apelido=apelido, logradouro=logradouro, bairro=str(escolhido.uuid))
        salvar_endereco(cliente, preenchimento, dados)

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
        dia, ou um dict `{dia da semana: lista}` — dia ausente não tem parada.
        Devolve as do primeiro dia, na ordem da grade."""
        hoje = hoje_parede()
        primeiro_dia = []
        for dias in range(1, DIAS_A_FRENTE + 1):
            dia = hoje + datetime.timedelta(days=dias)
            do_dia = grade.get(dia.weekday(), []) if isinstance(grade, dict) else grade
            for horario, vagas in do_dia:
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
            endereco=_enderecos_na_cidade(base.ocupante, parada.regiao).order_by("id").first(),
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
                [
                    ItemFixo(
                        pet=pet,
                        inicio=livres[0].inicio,
                        servicos=[base.banho],
                        profissional=livres[0].profissionais[0],
                    )
                ],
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
        motoristas = Agendamento.objects.filter(profissional__isnull=False, profissional__atende=False).count()
        if motoristas:
            falhas.append(f"{motoristas} agendamento(s) com profissional que não atende — só dirigir não é recurso (§3.2).")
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

    def _aplicar_senha(self, senha, senha_do_admin):
        """A mesma senha em todo login do cenário que exista no banco — inclusive
        os de uma carga anterior que a flag desta execução não recriou, e os do
        outro cenário, se o banco tiver os dois. O `admin` é a exceção (T-005):
        senha própria, porque a da tabela vai para os testadores da demonstração,
        e o superusuário vê todas as empresas, tutores e endereços."""
        for apelido in TODOS_OS_LOGINS:
            usuario = get_user_model().objects.filter(username=f"{apelido}@{DOMINIO}").first()
            if usuario is not None:
                usuario.set_password(senha_do_admin if apelido == "admin" else senha)
                usuario.save(update_fields=["password"])

    def _linhas_da_tabela(self):
        """`(login, papel, empresa · unidade, cai em)` — a mesma ordem de despacho
        de `nucleo.views.inicio`: vínculo com empresa, depois cliente, depois equipe."""
        linhas = []
        for apelido in TODOS_OS_LOGINS:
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

    def _imprimir(self, senha, senha_do_admin, linhas):
        self.stdout.write(self.style.SUCCESS("\nDados de demonstração prontos. Entre em /entrar/ com:\n"))
        self.stdout.write(f"  Senha (a mesma para todos os logins, menos o admin): {senha}\n")
        self.stdout.write(f"  {'LOGIN':<34}  {'PAPEL':<12}  {'EMPRESA · UNIDADE':<62}  CAI EM")
        for login, papel, unidade, cai_em in linhas:
            self.stdout.write(f"  {login:<34}  {papel:<12}  {unidade:<62}  {cai_em}")
        self.stdout.write(f"\n  Admin — senha própria, só da equipe; não entregue a quem testa: {senha_do_admin}")
        self.stdout.write(
            self.style.WARNING(
                "\nAs senhas mudam a cada execução — as mais recentes são as que valem. "
                "Só para desenvolvimento e para o ambiente de demonstração."
            )
        )
