"""Mudança que exige análise (`docs/arch/telas.md` §17.11.19 B15, 15a, C16, C17 — T-071).

**Toda mudança que exige análise fica pendente. Até a dona aprovar, vale o que já
estava aprovado** (C16): o pet shop continua na busca e recebendo reservas, e as
reservas marcadas não mudam. Valem por essa regra o **CNPJ novo**, a **chave Pix
nova** e o **endereço da loja**. A mudança pendente mora ao lado do campo que muda
(`Empresa.cnpj_novo`, `Empresa.chave_pix_nova`, `Fornecedor.endereco_novo_*` —
`docs/arch/modelagem-dados.md` §3.9.1); NULO é nada pendente.

- **Aprovar** copia o novo por cima do aprovado e zera o pendente; **recusar** só
  zera, com motivo, que o dono vê. As duas gravam a `AcaoAdministrativa` (D20) na
  mesma transação, com o fornecedor de cuja ficha a mudança foi decidida como alvo.
- **A primeira chave da empresa que já existe sem chave também é pendente** (15a):
  até a aprovação não há chave aprovada, e o checkout segue recusando.
- O cadastro novo (`RASCUNHO`/`RECUSADO`, nenhuma unidade da empresa aprovada) não
  passa por aqui: ele grava direto e a análise é a do cadastro inteiro (A13).

Aprovar e recusar são **serviço da equipe da plataforma, sem escopo de empresa**:
quem chama (a ação do Admin, o back-office da T-072) confere que é a equipe. Pedir e
cancelar são do dono: quem chama passa a empresa do login, nunca um id da requisição
(§16.1).

Locks: a mudança da `Empresa` trava só a `Empresa`; a do endereço, só o
`Fornecedor` — uma linha por operação, sem ordem a combinar com o cadastro.
"""

from django.db import IntegrityError, transaction

from regioes.services import normalizar_cep

from . import services
from .cadastro import STATUS_JA_APROVADOS, DadoRecusado, EnderecoDaLoja, conferir_endereco_da_loja
from .chave_pix import ChaveRecusada, normalizar_chave
from .models import AcaoAdministrativa, Empresa, Fornecedor

Mudanca = AcaoAdministrativa.Mudanca
Acao = AcaoAdministrativa.Acao

MENSAGEM_CONFIRMAR_CHAVE = "Confirme que a chave é da conta da empresa."
MENSAGEM_CHAVE_IGUAL_A_ATUAL = "Essa já é a chave Pix da empresa."
MENSAGEM_CHAVE_JA_EM_ANALISE = "Já há uma chave nova em análise. Cancele a troca para pedir outra."
MENSAGEM_ENDERECO_IGUAL_AO_ATUAL = "Esse já é o endereço da loja."
MENSAGEM_ENDERECO_JA_EM_ANALISE = "Já há um endereço novo em análise. Cancele a troca para pedir outro."
# A mesma frase do cadastro (`views_cadastro.MENSAGEM_CEP_FORA_DAS_REGIOES`, A4a).
MENSAGEM_CEP_FORA_DAS_REGIOES = "Ainda não atendemos aqui."
MENSAGEM_SO_DEPOIS_DE_APROVADO = "Antes da aprovação, a mudança é feita no próprio cadastro."
MENSAGEM_NADA_PENDENTE = "Não há {mudanca} esperando análise."
MENSAGEM_PENDENTE_MUDOU = "A mudança pendente mudou enquanto você conferia. Abra de novo e confira."
MENSAGEM_MOTIVO_OBRIGATORIO = "A recusa exige motivo — o dono vê."
MENSAGEM_SEM_ATOR = "Ação administrativa precisa de quem a fez."
MENSAGEM_SEM_ESPERADO = "Confira o valor pendente antes de aprovar."
MENSAGEM_ENDERECO_SO_PET_SHOP = "O endereço da loja é do Pet Shop."

_NOME_DA_MUDANCA = {
    Mudanca.CNPJ: "CNPJ novo",
    Mudanca.CHAVE_PIX: "chave Pix nova",
    Mudanca.ENDERECO: "endereço novo",
}

CAMPOS_DO_ENDERECO = ("cep", "logradouro", "numero", "complemento", "bairro_texto")


class MudancaRecusada(Exception):
    """A operação não passou — `str(erro)` é a mensagem da tela."""


# ─── O que está pendente ───


def endereco_pendente(fornecedor):
    """O endereço novo esperando análise, como `EnderecoDaLoja`, ou `None`. O CHECK
    `fornecedor_endereco_novo_inteiro` garante que é inteiro ou não existe."""
    if fornecedor.endereco_novo_cep is None:
        return None
    return EnderecoDaLoja(**{campo: getattr(fornecedor, f"endereco_novo_{campo}") for campo in CAMPOS_DO_ENDERECO})


def pendente(fornecedor, mudanca):
    """O valor pendente da `mudanca` — o que a dona confere —, ou `None`."""
    if mudanca == Mudanca.CNPJ:
        return fornecedor.empresa.cnpj_novo
    if mudanca == Mudanca.CHAVE_PIX:
        return fornecedor.empresa.chave_pix_nova
    return endereco_pendente(fornecedor)


def ultima_decisao(empresa, mudanca):
    """A última `AcaoAdministrativa` (aprovar ou recusar) da `mudanca` em qualquer
    unidade da empresa, ou `None` — a tela do dono mostra o motivo da recusa quando
    ela é a última palavra e nada está pendente (`cadastro-fornecedor.html` 24)."""
    return (
        AcaoAdministrativa.objects.filter(fornecedor__empresa=empresa, mudanca=mudanca)
        .order_by("-criado_em", "-id")
        .first()
    )


def empresa_ja_aprovada(empresa_id):
    return Fornecedor.objects.filter(empresa_id=empresa_id, status__in=STATUS_JA_APROVADOS).exists()


# ─── O dono pede ───


def pedir_troca_de_chave_pix(empresa, tipo, chave, confirmou):
    """A chave nova vira mudança pendente (B15) — e a primeira chave da empresa que
    já existe sem chave também (15a). Os tipos e o CPF recusado são os do cadastro
    (`chave_pix.normalizar_chave`, B12). `DadoRecusado` com o erro de cada campo.

    Uma troca por vez: com uma chave nova já em análise, o dono cancela antes de
    pedir outra (`cadastro-fornecedor.html` 23) — a dona nunca aprova uma chave que
    mudou depois que ela conferiu no app do banco."""
    erros = {}
    normalizada = None
    try:
        normalizada = normalizar_chave(tipo, chave)
    except ChaveRecusada as recusa:
        erros["chave"] = str(recusa)
    if not confirmou:
        erros["confirmo"] = MENSAGEM_CONFIRMAR_CHAVE
    if erros:
        raise DadoRecusado(erros)
    with transaction.atomic():
        atual = Empresa.objects.select_for_update().get(pk=empresa.pk)
        if not empresa_ja_aprovada(atual.pk):
            raise MudancaRecusada(MENSAGEM_SO_DEPOIS_DE_APROVADO)
        if atual.chave_pix_nova is not None:
            raise DadoRecusado({"chave": MENSAGEM_CHAVE_JA_EM_ANALISE})
        if normalizada == atual.chave_pix:
            raise DadoRecusado({"chave": MENSAGEM_CHAVE_IGUAL_A_ATUAL})
        atual.chave_pix_nova = normalizada
        atual.save(update_fields=["chave_pix_nova", "atualizado_em"])
    empresa.chave_pix_nova = normalizada
    return empresa


def pedir_troca_de_endereco(fornecedor, endereco):
    """O endereço novo da loja vira mudança pendente (C16). Só Pet Shop — o Pet
    Móvel não tem endereço de loja. Os campos passam pela mesma regra do cadastro
    (`cadastro.conferir_endereco_da_loja`), e o CEP fora das cidades do piloto é
    recusado com a frase do cadastro (A4a). A região e a coordenada só mudam na
    aprovação: a coordenada é a dona quem digita (A9).

    A consulta ao ViaCEP acontece ANTES da transação (G80). A tela é a "Dados do
    pet shop" (T-076)."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise services.TipoFornecedorInvalido(MENSAGEM_ENDERECO_SO_PET_SHOP)
    limpo = conferir_endereco_da_loja(endereco)
    cep = normalizar_cep(limpo.cep)
    if services.derivar_regiao_do_endereco(Fornecedor(endereco_cep=cep)) is None:
        raise DadoRecusado({"cep": MENSAGEM_CEP_FORA_DAS_REGIOES})
    novo = EnderecoDaLoja(cep=cep, **{campo: getattr(limpo, campo) for campo in CAMPOS_DO_ENDERECO[1:]})
    with transaction.atomic():
        atual = Fornecedor.objects.select_for_update().get(pk=fornecedor.pk)
        if atual.status not in STATUS_JA_APROVADOS:
            raise MudancaRecusada(MENSAGEM_SO_DEPOIS_DE_APROVADO)
        if atual.endereco_novo_cep is not None:
            raise DadoRecusado({"cep": MENSAGEM_ENDERECO_JA_EM_ANALISE})
        if all(getattr(novo, campo) == (getattr(atual, f"endereco_{campo}") or "") for campo in CAMPOS_DO_ENDERECO):
            raise DadoRecusado({"logradouro": MENSAGEM_ENDERECO_IGUAL_AO_ATUAL})
        for campo in CAMPOS_DO_ENDERECO:
            setattr(atual, f"endereco_novo_{campo}", getattr(novo, campo))
        atual.save(update_fields=[*(f"endereco_novo_{c}" for c in CAMPOS_DO_ENDERECO), "atualizado_em"])
    for campo in CAMPOS_DO_ENDERECO:
        setattr(fornecedor, f"endereco_novo_{campo}", getattr(novo, campo))
    return fornecedor


def cancelar_troca_da_empresa(empresa, mudanca):
    """"Cancelar a troca" (`cadastro-fornecedor.html` 23): o dono desiste do CNPJ
    novo ou da chave nova antes da análise. Não é ação administrativa — não grava
    histórico. Nada pendente é nada a fazer."""
    campo = {Mudanca.CNPJ: "cnpj_novo", Mudanca.CHAVE_PIX: "chave_pix_nova"}[mudanca]
    with transaction.atomic():
        atual = Empresa.objects.select_for_update().get(pk=empresa.pk)
        setattr(atual, campo, None)
        atual.save(update_fields=[campo, "atualizado_em"])
    setattr(empresa, campo, None)
    return empresa


def cancelar_troca_de_endereco(fornecedor):
    """O mesmo para o endereço novo da loja ("Dados do pet shop", T-076)."""
    with transaction.atomic():
        atual = Fornecedor.objects.select_for_update().get(pk=fornecedor.pk)
        for campo in CAMPOS_DO_ENDERECO:
            setattr(atual, f"endereco_novo_{campo}", None)
        atual.save(update_fields=[*(f"endereco_novo_{c}" for c in CAMPOS_DO_ENDERECO), "atualizado_em"])
    for campo in CAMPOS_DO_ENDERECO:
        setattr(fornecedor, f"endereco_novo_{campo}", None)
    return fornecedor


# ─── A dona decide ───


def _conferir(ator, valor_pendente, mudanca, esperado, exige_esperado=False):
    if ator is None:
        raise MudancaRecusada(MENSAGEM_SEM_ATOR)
    if valor_pendente is None:
        raise MudancaRecusada(MENSAGEM_NADA_PENDENTE.format(mudanca=_NOME_DA_MUDANCA[mudanca]))
    # `esperado`: o que a tela mostrou à dona. Se o pendente mudou no meio (o dono
    # cancelou e pediu outro), ela não aprova o que não viu. Na chave e no CNPJ é
    # obrigatório: a dona confere a chave no app do banco (B13) e aprova AQUELA.
    if esperado is None and exige_esperado:
        raise MudancaRecusada(MENSAGEM_SEM_ESPERADO)
    if esperado is not None and esperado != valor_pendente:
        raise MudancaRecusada(MENSAGEM_PENDENTE_MUDOU)


def _registrar(fornecedor, acao, mudanca, ator, motivo=""):
    AcaoAdministrativa.objects.create(ator=ator, acao=acao, mudanca=mudanca, fornecedor=fornecedor, motivo=motivo)


def aprovar_mudanca(fornecedor, mudanca, ator, *, esperado=None, latitude=None, longitude=None):
    """Aprova a mudança pendente: o novo passa a valer e o pendente zera, com o
    histórico na mesma transação (C16, D20). `fornecedor` é a ficha de onde a dona
    decide — a mudança de CNPJ e de chave é da empresa dele. `esperado` é o valor
    que a tela mostrou à dona: obrigatório na chave e no CNPJ; no endereço, quando
    vier, também é conferido.

    - **Chave Pix:** a partir do commit, o checkout e a *"Reserva criada"* mostram a
      chave nova (B15) — a chave que vale é sempre a aprovada.
    - **CNPJ:** o UNIQUE de `cnpj` fecha a corrida com outra empresa que tenha
      ganho o mesmo CNPJ no meio; vira a mensagem do cadastro, nunca 500 (A8, A34).
    - **Endereço da loja:** só Pet Shop, e com a **coordenada nova digitada pela
      dona** (A9) — a antiga mediria o km da busca a partir da loja velha (§4.18). A
      região sai do CEP novo (ViaCEP antes da transação, G80). As reservas futuras
      leem o endereço do `Fornecedor`, então passam a mostrar o novo (C17); o aviso a
      cada tutor com reserva (`notificacoes.md` §10, *"Endereço novo da loja"*) é da
      T-076, que constrói a porta do pedido."""
    if mudanca == Mudanca.ENDERECO:
        return _aprovar_endereco(fornecedor, ator, esperado, latitude, longitude)
    campo, campo_novo = ("cnpj", "cnpj_novo") if mudanca == Mudanca.CNPJ else ("chave_pix", "chave_pix_nova")
    try:
        with transaction.atomic():
            empresa = Empresa.objects.select_for_update().get(pk=fornecedor.empresa_id)
            valor = getattr(empresa, campo_novo)
            _conferir(ator, valor, mudanca, esperado, exige_esperado=True)
            setattr(empresa, campo, valor)
            setattr(empresa, campo_novo, None)
            empresa.save(update_fields=[campo, campo_novo, "atualizado_em"])
            _registrar(fornecedor, Acao.APROVAR_MUDANCA, mudanca, ator)
    except IntegrityError as erro:
        # Só o CNPJ tem UNIQUE a colidir; na chave, o erro sobe como é (§4.20 — a
        # frase do CNPJ diria à dona a coisa errada).
        if mudanca != Mudanca.CNPJ:
            raise
        raise MudancaRecusada(services._mensagem_cnpj_ja_cadastrado()) from erro
    fornecedor.empresa = empresa
    return fornecedor


def _aprovar_endereco(fornecedor, ator, esperado, latitude, longitude):
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise services.TipoFornecedorInvalido(MENSAGEM_ENDERECO_SO_PET_SHOP)
    lido = Fornecedor.objects.get(pk=fornecedor.pk)
    novo = endereco_pendente(lido)
    _conferir(ator, novo, Mudanca.ENDERECO, esperado)
    # `CoordenadaRecusada` sobe com o campo, como em `definir_coordenada` (A9).
    latitude, longitude = services.ler_coordenadas(latitude, longitude)
    regiao = services.derivar_regiao_do_endereco(Fornecedor(endereco_cep=novo.cep))
    if regiao is None:
        raise MudancaRecusada(MENSAGEM_CEP_FORA_DAS_REGIOES)
    with transaction.atomic():
        atual = Fornecedor.objects.select_for_update().get(pk=fornecedor.pk)
        # A região foi resolvida fora da transação: se o pendente mudou no meio, ela
        # é a de outro CEP.
        if endereco_pendente(atual) != novo:
            raise MudancaRecusada(MENSAGEM_PENDENTE_MUDOU)
        for campo in CAMPOS_DO_ENDERECO:
            setattr(atual, f"endereco_{campo}", getattr(novo, campo))
            setattr(atual, f"endereco_novo_{campo}", None)
        atual.endereco_regiao = regiao
        atual.endereco_latitude = latitude
        atual.endereco_longitude = longitude
        atual.save(
            update_fields=[
                *(f"endereco_{c}" for c in CAMPOS_DO_ENDERECO),
                *(f"endereco_novo_{c}" for c in CAMPOS_DO_ENDERECO),
                "endereco_regiao",
                "endereco_latitude",
                "endereco_longitude",
                "atualizado_em",
            ]
        )
        _registrar(atual, Acao.APROVAR_MUDANCA, Mudanca.ENDERECO, ator)
    return atual


def recusar_mudanca(fornecedor, mudanca, ator, motivo, *, esperado=None):
    """Recusa a mudança pendente com motivo, que o dono vê (C15, C16): o pendente
    zera e o aprovado continua valendo — a chave atual continua recebendo."""
    motivo = (motivo or "").strip()
    if not motivo:
        raise MudancaRecusada(MENSAGEM_MOTIVO_OBRIGATORIO)
    with transaction.atomic():
        if mudanca == Mudanca.ENDERECO:
            atual = Fornecedor.objects.select_for_update().get(pk=fornecedor.pk)
            _conferir(ator, endereco_pendente(atual), mudanca, esperado)
            for campo in CAMPOS_DO_ENDERECO:
                setattr(atual, f"endereco_novo_{campo}", None)
            atual.save(update_fields=[*(f"endereco_novo_{c}" for c in CAMPOS_DO_ENDERECO), "atualizado_em"])
        else:
            campo_novo = "cnpj_novo" if mudanca == Mudanca.CNPJ else "chave_pix_nova"
            empresa = Empresa.objects.select_for_update().get(pk=fornecedor.empresa_id)
            _conferir(ator, getattr(empresa, campo_novo), mudanca, esperado)
            setattr(empresa, campo_novo, None)
            empresa.save(update_fields=[campo_novo, "atualizado_em"])
        _registrar(fornecedor, Acao.RECUSAR_MUDANCA, mudanca, ator, motivo)
    fornecedor.refresh_from_db()
    return fornecedor
