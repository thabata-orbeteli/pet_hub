from django.conf import settings
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q, Value
from django.db.models.functions import Mod
from django.db.models.lookups import Exact

from nucleo.managers import QuerySetComFornecedorComoDono, QuerySetDoFornecedor
from nucleo.models import ModeloBase, ModeloImutavel
from regioes.model_fields import CampoCep

from .validadores import validar_cnpj

# §3.5.1 — passo da grade, em minutos, e o ÚNICO nome dela (E3.x2): os CHECKs
# em segundos e o passo em timedelta de `agendamentos` derivam daqui.
# Estrutura, não parâmetro de negócio (§4.12). Mora em `fornecedores` para não
# inverter a dependência (agendamentos importa fornecedores, nunca o contrário).
MINUTOS_DA_GRADE = 30

# §3.8.5 (T-038) — a faixa geográfica da coordenada da loja. Estrutura, não
# parâmetro de negócio (§4.12): é o que latitude e longitude podem ser na Terra.
# Os CHECKs, os validadores do campo e `services.definir_coordenada` leem daqui.
LATITUDE_MAXIMA = Decimal(90)
LONGITUDE_MAXIMA = Decimal(180)
MENSAGEM_LATITUDE_FORA_DA_FAIXA = "A latitude vai de -90 a 90."
MENSAGEM_LONGITUDE_FORA_DA_FAIXA = "A longitude vai de -180 a 180."


class Empresa(ModeloBase):
    """A pessoa jurídica — o CNPJ (§3.9.1). Quem assina o contrato, recebe o
    dinheiro e tem a subconta no gateway."""

    # Obrigatória e separada do nome exibido ao tutor (`Fornecedor.nome`) —
    # §17.11.19 A1. É o recebedor que o checkout manda conferir (B14).
    razao_social = models.CharField(max_length=200)
    # Só os 14 dígitos. Único: a multi-unidade é N `Fornecedor` na MESMA
    # `Empresa`, então o CNPJ nunca repete entre empresas (§17.11.19 A8). O
    # validator confere os dígitos verificadores no Admin e no `full_clean`; o
    # cadastro e a troca passam por `services.conferir_cnpj`, que também recusa o
    # CNPJ já cadastrado com a mensagem da tela.
    cnpj = models.CharField("CNPJ", max_length=14, unique=True, validators=[validar_cnpj])
    # NULO — o ponto 5 (gateway) não fechou. §1.1: adia a funcionalidade, nunca
    # o espaço no modelo.
    subconta_gateway_id = models.CharField(max_length=100, null=True, blank=True)
    # Dados de recebimento do MVP (§3.9.1): o tutor paga por Pix direto ao pet
    # shop, e o titular da chave é o CNPJ. NULO = ainda sem chave. Tipo e
    # formato (CPF recusado) são da T-071; o checkout que a mostra, da T-013.
    chave_pix = models.CharField("chave Pix", max_length=77, null=True, blank=True)

    # ─── Mudanças pendentes (§17.11.19 C16) — junto do campo que mudam ───
    # NULO = nada pendente. Até a dona aprovar, vale o aprovado (`cnpj`,
    # `chave_pix`); aprovar copia o novo por cima e zera o pendente, recusar
    # só zera. O motivo da recusa mora no histórico (`AcaoAdministrativa`). Quem
    # escreve e aprova é a T-071.
    # Único como o `cnpj`: duas empresas esperando o MESMO CNPJ colidiriam na
    # aprovação. O cruzamento com o `cnpj` das outras é do serviço.
    cnpj_novo = models.CharField(
        "CNPJ novo (pendente)", max_length=14, null=True, blank=True, unique=True, validators=[validar_cnpj]
    )
    chave_pix_nova = models.CharField("chave Pix nova (pendente)", max_length=77, null=True, blank=True)
    # `cancelamentos.md` §7.5 (T-089): o dono pode mandar à mão a consulta de atraso
    # antes da 1h30, e decide se o `OPERADOR` também pode. Desligada até o dono ligar.
    # `db_default`: o INSERT à mão dos testes e do seed não precisa conhecer a coluna.
    operador_consulta_atraso = models.BooleanField(
        "o operador pode perguntar ao tutor sobre o atraso", default=False, db_default=False
    )

    # T-076 (`docs/arch/telas.md` §17.11.19 item 27): o `{empresa}` do login da equipe
    # (`{empresa}.{posto}`), preenchido pelo sistema no primeiro login e fixo depois —
    # trocar o nome do pet shop não muda o login de ninguém. NULO = ainda sem login de
    # equipe. Único (parcial: só onde há): é ele que faz o nome de usuário nunca
    # colidir entre empresas, e o "já existe" da tela só falar da própria empresa.
    prefixo_login = models.CharField("prefixo dos logins da equipe", max_length=30, null=True, blank=True)

    class Meta:
        verbose_name = "empresa"
        verbose_name_plural = "empresas"
        constraints = [
            models.UniqueConstraint(
                fields=["prefixo_login"],
                condition=Q(prefixo_login__isnull=False),
                name="empresa_prefixo_login_unico",
            ),
            # Pendente igual ao aprovado não é mudança — é uma linha que a dona
            # aprovaria sem ter o que conferir. `IS DISTINCT FROM` do lado do
            # NULO: sem pendente, passa.
            models.CheckConstraint(
                condition=Q(cnpj_novo__isnull=True) | ~Q(cnpj_novo=F("cnpj")),
                name="empresa_cnpj_novo_diferente_do_atual",
                violation_error_message="O CNPJ novo é igual ao atual.",
            ),
            models.CheckConstraint(
                condition=Q(chave_pix_nova__isnull=True) | Q(chave_pix__isnull=True) | ~Q(chave_pix_nova=F("chave_pix")),
                name="empresa_chave_pix_nova_diferente_da_atual",
                violation_error_message="A chave Pix nova é igual à atual.",
            ),
        ]

    def __str__(self):
        return self.razao_social


class Fornecedor(ModeloBase):
    """A unidade de atendimento (§3.2) — um pet shop fixo ou um pet móvel.

    O endereço é inline, não reaproveita `contas.Endereco`: cardinalidade
    (um só, sempre), ciclo de vida (do fornecedor, não do cliente) e
    sensibilidade (público, aparece na listagem) diferentes (§3.8.4, §16.3).
    """

    class Tipo(models.TextChoices):
        FIXO = "FIXO", "Fixo"
        MOVEL = "MOVEL", "Móvel"

    class Status(models.TextChoices):
        """§17.11.19 A5 — `RASCUNHO → EM_ANALISE → APROVADO | RECUSADO`;
        `RECUSADO` corrige e volta a `EM_ANALISE`; `APROVADO ↔ PAUSADO`; "Cancelar
        envio e editar" volta de `EM_ANALISE` a `RASCUNHO`. As transições valem em
        `services.TRANSICOES_DE_STATUS`. Substitui o antigo `ativo` (5a): só
        `APROVADO` aparece na busca e recebe reserva nova."""

        RASCUNHO = "RASCUNHO", "Rascunho"
        EM_ANALISE = "EM_ANALISE", "Em análise"
        APROVADO = "APROVADO", "Aprovado"
        RECUSADO = "RECUSADO", "Recusado"
        PAUSADO = "PAUSADO", "Pausado"

    class TaxiDogModo(models.TextChoices):
        """§3.5.4, `architecture.md` §4.9 — três estados, nunca um booleano e um
        preço que pode ser zero: "incluso" é decisão do dono, não "com taxa a
        R$ 0,00" esquecido."""

        NAO_OFERECE = "NAO_OFERECE", "Não oferece"
        COM_TAXA = "COM_TAXA", "Oferece com taxa"
        INCLUSO = "INCLUSO", "Oferece incluso"

    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="fornecedores")
    nome = models.CharField(max_length=150)
    tipo = models.CharField(max_length=5, choices=Tipo.choices)
    # §17.11.19 A5/5a — substitui o antigo `ativo`, que o modelo já não tem (a
    # coluna fica no banco até a T-085, sem leitor: expand/contract).
    # Nasce `RASCUNHO`: a aprovação é sempre manual, pela dona (A7), e um
    # fornecedor criado por qualquer porta (autocadastro, Admin, ORM) só aparece
    # depois dela. Pausar é a operação real de "desativar" (§13.8); apagar nunca
    # acontece em produção. Sem CHECK no banco, como `tipo`: valor fora da lista
    # não é `APROVADO`, então falha fechado (fora da busca e da reserva).
    # `db_default` também: o código antigo, no ar durante o `migrate`, cria
    # fornecedor sem mandar `status` (expand/contract, migration 0007).
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.RASCUNHO, db_default=Status.RASCUNHO
    )

    # §3.9.1 — o contato da UNIDADE (quem atende), não da `Empresa`: a loja e a
    # van de uma mesma empresa podem ter números diferentes. Visível ao tutor —
    # o "Ligar para o {pet shop}" da reserva cancelada e da expirada (T-013).
    # Vazio = sem botão (a tela não inventa contato). Texto como o dono digitou;
    # o formato é do autocadastro (T-070). `db_default` pelo mesmo expand/contract
    # do `status`: o código no ar durante o `migrate` não manda o campo.
    telefone_contato = models.CharField("telefone de contato", max_length=20, blank=True, default="", db_default="")

    endereco_cep = CampoCep()
    endereco_logradouro = models.CharField(max_length=200)
    endereco_numero = models.CharField(max_length=20)
    endereco_complemento = models.CharField(max_length=100, blank=True)
    endereco_bairro_texto = models.CharField(max_length=100, blank=True)
    # Derivada do CEP via regioes.services — mesmo mecanismo do Endereco do
    # cliente (§3.8.1). NULA se o CEP não cair em região curada.
    endereco_regiao = models.ForeignKey(
        "regioes.Regiao",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fornecedores",
    )
    # Coordenada da loja (§3.8.5, T-038): **digitada pela dona na aprovação, no
    # back-office, só para Pet Shop** (`docs/arch/telas.md` §17.11.19 A9) — sem
    # geocodificador, que é step 2 (`architecture.md` §6, 19/11). É dela que sai a
    # distância da busca (T-039). O Pet Móvel não tem: vai até o tutor. As duas
    # juntas ou nenhuma, dentro da faixa — CHECKs abaixo e `clean()`; quem grava é
    # `services.definir_coordenada` (a tela é da T-072; o Admin é emergência).
    endereco_latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(-LATITUDE_MAXIMA, MENSAGEM_LATITUDE_FORA_DA_FAIXA),
            MaxValueValidator(LATITUDE_MAXIMA, MENSAGEM_LATITUDE_FORA_DA_FAIXA),
        ],
    )
    endereco_longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(-LONGITUDE_MAXIMA, MENSAGEM_LONGITUDE_FORA_DA_FAIXA),
            MaxValueValidator(LONGITUDE_MAXIMA, MENSAGEM_LONGITUDE_FORA_DA_FAIXA),
        ],
    )

    # Endereço da loja novo, pendente (§17.11.19 C16): até a dona aprovar, vale
    # o `endereco_*` acima — as reservas e a busca nem veem este. NULO = nada
    # pendente; o CHECK `fornecedor_endereco_novo_inteiro` não deixa pendente
    # pela metade. A região e a coordenada não têm pendente: a região se deriva
    # do CEP e a coordenada é digitada pela dona na aprovação (A9). Quem escreve
    # e aprova é a T-071.
    endereco_novo_cep = CampoCep("CEP novo (pendente)", null=True, blank=True)
    endereco_novo_logradouro = models.CharField("logradouro novo (pendente)", max_length=200, null=True, blank=True)
    endereco_novo_numero = models.CharField("número novo (pendente)", max_length=20, null=True, blank=True)
    endereco_novo_complemento = models.CharField("complemento novo (pendente)", max_length=100, null=True, blank=True)
    endereco_novo_bairro_texto = models.CharField("bairro novo (pendente)", max_length=100, null=True, blank=True)

    # Taxi dog (§3.5.4) — só relevante para FIXO.
    # A declaração (T-011). Oferecer de fato é a declaração MAIS a área em bairros
    # ativos (`AtendimentoRegiao` TAXI_DOG, §3.6.10) — `fornecedores.services`.
    # Coluna nova com padrão "não oferece", sem backfill: ninguém passa a
    # oferecer sem ter declarado.
    taxi_dog_modo = models.CharField(
        "taxi dog", max_length=11, choices=TaxiDogModo.choices, default=TaxiDogModo.NAO_OFERECE
    )
    # Só com taxa, e maior que zero (CHECK `fornecedor_taxi_dog_preco_so_com_taxa`).
    # Cobrado por reserva, não por pet; a `Reserva` congela o valor (§3.6.2).
    taxi_dog_preco_centavos = models.PositiveIntegerField(
        "preço do taxi dog (centavos)",
        null=True,
        blank=True,
        help_text="Por reserva, não por pet. Só com taxa; no incluso fica em branco.",
    )
    # O tempo médio de deslocamento (§3.5.4.5) — vale para os DOIS tipos:
    # - Pet Shop: soma na antecedência mínima de quem pede taxi dog (§3.5.7) —
    #   por isso oferecer taxi dog exige o campo preenchido;
    # - Pet Móvel: é a chegada prevista da van ao próximo cliente depois da
    #   conclusão do anterior, e a MEDIÇÃO que confirma "trânsito" no aviso de
    #   atraso (`notificacoes.md` §6.4) — por isso o móvel o exige no `clean()`.
    # Anulável no banco: o Pet Shop sem taxi dog não precisa dele.
    deslocamento_medio_minutos = models.PositiveIntegerField(null=True, blank=True)
    teto_tempo_fora_minutos = models.PositiveIntegerField(null=True, blank=True)
    # Duração do agendamento (§3.4.3) — os dois tipos.
    buffer_minutos = models.PositiveIntegerField(default=0)
    # Teto de vagas simultâneas (§3.5.5.6) — só relevante para MOVEL. Anulável
    # no banco; obrigatório para MOVEL no clean() (3.5.5.9). Múltiplo de 30
    # porque o teto trata cada parada como [início, início + duração) na
    # grade (§3.5.1).
    duracao_vaga_minutos = models.PositiveIntegerField(null=True, blank=True)

    objects = QuerySetDoFornecedor.as_manager()

    class Meta:
        verbose_name = "fornecedor"
        verbose_name_plural = "fornecedores"
        constraints = [
            models.CheckConstraint(
                condition=Q(duracao_vaga_minutos__isnull=True)
                | (
                    Q(duracao_vaga_minutos__gt=0)
                    & Q(Exact(Mod(F("duracao_vaga_minutos"), Value(MINUTOS_DA_GRADE)), Value(0)))
                ),
                name="fornecedor_duracao_vaga_na_grade",
                violation_error_message="A duração da vaga é em blocos de 30 minutos (§3.5.1).",
            ),
            # §4.9, §4.18 — cada estado do taxi dog tem uma forma só. O preço existe
            # só com taxa, e maior que zero: "incluso" nunca é "com taxa a R$ 0,00",
            # e preço esquecido em quem não cobra não vira cobrança depois. O
            # `isnull=False` explícito fecha o NULL — sem ele, `preço > 0` com preço
            # nulo dá NULL, e CHECK com NULL passa. Literais, e não `TaxiDogModo`:
            # o `Meta` aninhado não enxerga o corpo da classe.
            models.CheckConstraint(
                condition=Q(
                    taxi_dog_modo="COM_TAXA",
                    taxi_dog_preco_centavos__isnull=False,
                    taxi_dog_preco_centavos__gt=0,
                )
                | (~Q(taxi_dog_modo="COM_TAXA") & Q(taxi_dog_preco_centavos__isnull=True)),
                name="fornecedor_taxi_dog_preco_so_com_taxa",
                violation_error_message="O preço do taxi dog existe só com taxa, e é maior que zero.",
            ),
            # §17.11.19 C16 — o endereço novo pendente é inteiro ou não existe: CEP,
            # logradouro e número juntos, e complemento/bairro só com eles.
            models.CheckConstraint(
                condition=Q(
                    endereco_novo_cep__isnull=True,
                    endereco_novo_logradouro__isnull=True,
                    endereco_novo_numero__isnull=True,
                    endereco_novo_complemento__isnull=True,
                    endereco_novo_bairro_texto__isnull=True,
                )
                | Q(
                    endereco_novo_cep__isnull=False,
                    endereco_novo_logradouro__isnull=False,
                    endereco_novo_numero__isnull=False,
                ),
                name="fornecedor_endereco_novo_inteiro",
                violation_error_message="O endereço novo precisa de CEP, logradouro e número.",
            ),
            # §3.9.2, §3.5.7 — só o Pet Shop oferece (no móvel a van é o pet shop), e
            # quem oferece tem o deslocamento médio que soma na antecedência.
            models.CheckConstraint(
                condition=Q(taxi_dog_modo="NAO_OFERECE")
                | Q(tipo="FIXO", deslocamento_medio_minutos__isnull=False),
                name="fornecedor_taxi_dog_so_no_fixo_com_deslocamento",
                violation_error_message="Taxi dog só no Pet Shop, e com o deslocamento médio preenchido.",
            ),
            # §3.8.5 (T-038) — a coordenada é inteira (as duas) ou não existe, e
            # dentro da faixa: meia coordenada ou fora da Terra daria uma distância
            # inventada na busca (§4.18). A faixa vem das constantes do módulo, que o
            # `Meta` enxerga (o que ele não enxerga é o corpo da classe).
            models.CheckConstraint(
                condition=Q(endereco_latitude__isnull=True, endereco_longitude__isnull=True)
                | Q(
                    # `isnull=False` explícito: sem ele, a latitude sozinha passa —
                    # `longitude >= -180` com NULO dá NULL, e CHECK com NULL passa.
                    endereco_latitude__isnull=False,
                    endereco_longitude__isnull=False,
                    endereco_latitude__gte=-LATITUDE_MAXIMA,
                    endereco_latitude__lte=LATITUDE_MAXIMA,
                    endereco_longitude__gte=-LONGITUDE_MAXIMA,
                    endereco_longitude__lte=LONGITUDE_MAXIMA,
                ),
                name="fornecedor_coordenada_inteira_e_na_faixa",
                violation_error_message="A coordenada tem latitude e longitude, dentro da faixa.",
            ),
            # §17.11.19 A9 — só o Pet Shop tem coordenada; o Pet Móvel vai até o tutor.
            models.CheckConstraint(
                condition=Q(tipo="FIXO")
                | Q(endereco_latitude__isnull=True, endereco_longitude__isnull=True),
                name="fornecedor_coordenada_so_no_pet_shop",
                violation_error_message="Pet Móvel não tem coordenada.",
            ),
        ]

    def clean(self):
        super().clean()
        if self.tipo == self.Tipo.MOVEL and self.duracao_vaga_minutos is None:
            raise ValidationError(
                {"duracao_vaga_minutos": "Fornecedor móvel precisa da duração da vaga — é o teto das vagas (§3.5.5.6)."}
            )
        if self.tipo == self.Tipo.MOVEL and self.deslocamento_medio_minutos is None:
            raise ValidationError(
                {
                    "deslocamento_medio_minutos": (
                        "Fornecedor móvel precisa do deslocamento médio — é a previsão de chegada da van "
                        "ao próximo cliente (§3.5.4.5)."
                    )
                }
            )
        self._clean_taxi_dog()
        self._clean_coordenada()

    def _clean_coordenada(self):
        """Os dois CHECKs da coordenada com a mensagem no campo. O móvel fala no
        `tipo`, como o taxi dog: o inline da Empresa mostra o `tipo` e não a
        coordenada, e erro num campo fora do formulário vira `ValueError` (500).
        A faixa fica com os validadores do campo, que rodam antes."""
        latitude, longitude = self.endereco_latitude, self.endereco_longitude
        if latitude is None and longitude is None:
            return
        if self.tipo != self.Tipo.FIXO:
            raise ValidationError(
                {"tipo": "Pet Móvel não tem coordenada — deixe a latitude e a longitude em branco."}
            )
        if latitude is None:
            raise ValidationError({"endereco_latitude": "Com a longitude, a latitude também é obrigatória."})
        if longitude is None:
            raise ValidationError({"endereco_longitude": "Com a latitude, a longitude também é obrigatória."})

    def _clean_taxi_dog(self):
        """Os dois CHECKs do taxi dog com a mensagem no campo — nas duas portas do
        Admin. O inline da Empresa não mostra o taxi dog, mas mostra o `tipo`: por
        isso a troca para Pet Móvel de quem oferece fala no `tipo` (erro num campo
        fora do formulário vira `ValueError`, um 500). Nesse inline os CHECKs não
        rodam — o Django pula a constraint que lê campo fora do formulário —, e é
        este `clean()` que segura."""
        erros = {}
        oferece = self.taxi_dog_modo != self.TaxiDogModo.NAO_OFERECE
        if oferece and self.tipo != self.Tipo.FIXO:
            erros["tipo"] = (
                "Este fornecedor oferece taxi dog, que só existe no Pet Shop. Marque “Não oferece” "
                "na tela do fornecedor antes de trocar o tipo."
            )
        elif oferece and self.deslocamento_medio_minutos is None:
            erros["deslocamento_medio_minutos"] = (
                "Quem oferece taxi dog precisa do deslocamento médio — ele soma na antecedência (§3.5.7)."
            )
        preco = self.taxi_dog_preco_centavos
        if self.taxi_dog_modo == self.TaxiDogModo.COM_TAXA and not preco:
            erros["taxi_dog_preco_centavos"] = (
                "Com taxa, o preço do taxi dog é maior que zero. Para não cobrar, marque “Oferece incluso”."
            )
        elif self.taxi_dog_modo != self.TaxiDogModo.COM_TAXA and preco is not None:
            erros["taxi_dog_preco_centavos"] = (
                "O preço do taxi dog só existe com taxa — no incluso e no “Não oferece”, deixe em branco."
            )
        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            super().save(*args, **kwargs)
            return
        # Import local: services importa models (Fornecedor, PoliticaCondicao),
        # o inverso fecharia o ciclo. Fica no save(), não só no Admin, porque
        # o invariante do §4.9 (nunca linha ausente) não pode depender de
        # quem criou o Fornecedor — Admin, ORM direto, autocadastro ou fixture.
        from .services import criar_politicas_condicao_padrao

        # T-070 (A35, `docs/status.md` §13): inserir o fornecedor e as três
        # políticas é UM passo. Fora de um `atomic`, uma falha no segundo deixaria
        # um fornecedor sem as políticas — a linha ausente que o §4.9 proíbe. Dentro
        # do `atomic` de quem chama, vira um savepoint.
        with transaction.atomic():
            super().save(*args, **kwargs)
            criar_politicas_condicao_padrao(self)

    @property
    def aprovado(self):
        """§17.11.19 A6 — a ÚNICA leitura do status para "pode receber reserva
        nova / aparecer na busca"; as consultas usam `Q(status=APROVADO)`."""
        return self.status == self.Status.APROVADO

    def __str__(self):
        return f"{self.nome} ({self.get_tipo_display()})"


class Van(ModeloBase):
    """É o pet shop, no fornecedor móvel — nunca coexiste com `Veiculo`
    (§3.9.2). A exclusividade é regra de serviço, não de banco: ver
    `fornecedores.services`."""

    # PROTECT: Agendamento.van_id é o eixo do relatório de custo por van
    # (§3.9.3) — apagar a van em silêncio faria o relatório mentir.
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="vans")
    apelido = models.CharField(max_length=50)
    placa = models.CharField(max_length=10)
    ativa = models.BooleanField(default=True)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "van"
        verbose_name_plural = "vans"

    def __str__(self):
        return self.apelido


class Veiculo(ModeloBase):
    """Veículo de TRANSPORTE do taxi dog — só existe no fornecedor fixo.
    Nunca coexiste com `Van` no mesmo fornecedor (§3.9.2)."""

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="veiculos")
    apelido = models.CharField(max_length=50)
    placa = models.CharField(max_length=10)
    capacidade_pets = models.PositiveIntegerField()

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "veículo do taxi dog"
        verbose_name_plural = "veículos do taxi dog"

    def __str__(self):
        return self.apelido


class Profissional(ModeloBase):
    """Pessoa vinculada ao fornecedor (§3.2). Sem login no MVP: `user` fica
    nulo (§8.3).

    As funções **não são exclusivas** (G134, decisão de 13/12/2026): a mesma
    pessoa pode atender e dirigir, no Pet Shop (o taxi dog) e no Pet Móvel (a
    van). Dois booleanos, e não uma lista nem uma tabela de vínculo, porque as
    funções são duas e fixas, e quem lê pergunta sempre "esta pessoa atende?" ou
    "esta pessoa dirige?" — um filtro simples, indexável, sem JOIN. O CHECK
    `profissional_tem_funcao` recusa a pessoa sem função nenhuma.

    O que a não exclusividade cria — a mesma pessoa não está num banho e numa
    viagem do taxi dog no mesmo horário — é a trava `motorista_sem_banho_no_horario`
    (`docs/arch/concorrencia-agenda.md` §10.2), um trigger no banco: a ocupação
    cruza duas tabelas e não cabe numa exclusion constraint."""

    # PROTECT pelo mesmo motivo de Van: Agendamento.profissional é registro
    # histórico de quem executou (§3.2).
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="profissionais")
    nome = models.CharField(max_length=150)
    ativo = models.BooleanField(default=True)
    atende = models.BooleanField("atende", default=False, help_text="Dá banho e tosa.")
    dirige = models.BooleanField(
        "dirige",
        default=False,
        help_text="Dirige o taxi dog (Pet Shop) ou a van (Pet Móvel).",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="profissionais",
    )

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "profissional"
        verbose_name_plural = "profissionais"
        constraints = [
            models.CheckConstraint(
                condition=Q(atende=True) | Q(dirige=True),
                name="profissional_tem_funcao",
                violation_error_message="Marque o que a pessoa faz: atende, dirige ou as duas coisas.",
            ),
        ]

    def __str__(self):
        return self.nome

    @property
    def funcoes_display(self):
        """*"Atende"*, *"Dirige"* ou *"Atende e dirige"* — o rótulo das telas."""
        if self.atende and self.dirige:
            return "Atende e dirige"
        return "Atende" if self.atende else "Dirige"


class AtendimentoRegiao(ModeloBase):
    """O que o fornecedor declara atender (§3.8.3) — cobertura, não agenda
    (§3.5.5.8). `TAXI_DOG` só em fornecedor fixo, `ATENDIMENTO_MOVEL` só em
    móvel — validado em `fornecedores.services`, não em constraint (cruza
    com `Fornecedor.tipo`, não é expressável numa tabela só, §4.19)."""

    class Tipo(models.TextChoices):
        TAXI_DOG = "TAXI_DOG", "Taxi dog"
        ATENDIMENTO_MOVEL = "ATENDIMENTO_MOVEL", "Atendimento móvel"

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.CASCADE, related_name="atendimentos_regiao")
    regiao = models.ForeignKey("regioes.Regiao", on_delete=models.PROTECT, related_name="atendimentos")
    tipo = models.CharField(max_length=18, choices=Tipo.choices)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "região atendida"
        verbose_name_plural = "regiões atendidas"
        constraints = [
            models.UniqueConstraint(
                fields=["fornecedor", "regiao", "tipo"],
                name="atendimento_regiao_unico",
            ),
        ]

    def __str__(self):
        return f"{self.fornecedor} → {self.regiao} ({self.tipo})"


class PoliticaCondicao(ModeloBase):
    """§3.3.1, §4.9 — declaração de aptidão do fornecedor por condição do pet.
    Ausência de linha é ambígua, e o §4.9 proíbe isso: as três nascem junto
    com o `Fornecedor` (ver `Fornecedor.save()`), sempre com `atende=False` —
    estado explícito e conservador, a plataforma não promete o que ninguém
    declarou. O dono revisa no Admin.

    Recorte MVP (§3.3.1): o tempo entra, o dinheiro espera —
    `acrescimo_tipo`/`acrescimo_valor` são o espaço reservado do step 2.
    """

    class AcrescimoTipo(models.TextChoices):
        NENHUM = "NENHUM", "Nenhum"
        VALOR = "VALOR", "Valor fixo"
        PERCENTUAL = "PERCENTUAL", "Percentual"

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.CASCADE, related_name="politicas_condicao")
    condicao = models.ForeignKey("pets.CondicaoPet", on_delete=models.PROTECT, related_name="politicas")
    atende = models.BooleanField(default=False)
    acrescimo_minutos = models.PositiveIntegerField(default=0)
    # step 2 — reservado nulo (§1.1: adia a funcionalidade, nunca o espaço).
    acrescimo_tipo = models.CharField(max_length=10, choices=AcrescimoTipo.choices, default=AcrescimoTipo.NENHUM)
    acrescimo_valor = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "política de condição"
        verbose_name_plural = "políticas de condição"
        constraints = [
            models.UniqueConstraint(fields=["fornecedor", "condicao"], name="politica_condicao_unica_por_fornecedor"),
        ]

    def __str__(self):
        return f"{self.fornecedor} · {self.condicao} ({'atende' if self.atende else 'não atende'})"


class AcaoAdministrativa(ModeloImutavel):
    """§17.11.19 D20 — o histórico ÚNICO de ações administrativas: ator, ação,
    alvo, motivo, data. **Só inserção**: a recusa de `UPDATE` e `DELETE` mora no
    banco, num trigger (migration 0006) — o mesmo desenho do `AgendamentoEvento`
    (§3.7.5), porque é o registro que a ficha mostra e que responde "quem
    recusou, quando e por quê". Por causa do trigger, **toda FK daqui é
    `PROTECT`**: `SET_NULL` emitiria `UPDATE` e `CASCADE` emitiria `DELETE`.

    O alvo é o fornecedor ou o cliente — exatamente um (CHECK
    `acao_administrativa_um_alvo`). **Bloquear e desbloquear (cliente ou
    fornecedor) são step 2** (09/12/2026, Thábata — o banimento se pensa lá): a
    coluna `cliente` e as duas ações nascem agora só como espaço, para o histórico
    continuar único (§1.1); nada no MVP as grava, e as regras delas (motivo,
    LGPD) são do step 2. A mudança
    pendente de CNPJ e de chave Pix é da `Empresa`, mas o alvo registrado é o
    fornecedor de cuja ficha ela foi pedida — é a ficha que mostra o histórico."""

    class Acao(models.TextChoices):
        APROVAR = "APROVAR", "Aprovou o cadastro"
        RECUSAR = "RECUSAR", "Recusou o cadastro"
        PAUSAR = "PAUSAR", "Pausou"
        REATIVAR = "REATIVAR", "Reativou"
        APROVAR_MUDANCA = "APROVAR_MUDANCA", "Aprovou a mudança"
        RECUSAR_MUDANCA = "RECUSAR_MUDANCA", "Recusou a mudança"
        BLOQUEAR = "BLOQUEAR", "Bloqueou o cliente"
        DESBLOQUEAR = "DESBLOQUEAR", "Desbloqueou o cliente"

    class Mudanca(models.TextChoices):
        """Qual mudança pendente (§17.11.19 C16) a ação aprovou ou recusou."""

        CNPJ = "CNPJ", "CNPJ"
        CHAVE_PIX = "CHAVE_PIX", "Chave Pix"
        ENDERECO = "ENDERECO", "Endereço da loja"

    ator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="acoes_administrativas")
    acao = models.CharField(max_length=15, choices=Acao.choices)
    mudanca = models.CharField(max_length=9, choices=Mudanca.choices, null=True, blank=True)
    fornecedor = models.ForeignKey(
        Fornecedor, on_delete=models.PROTECT, null=True, blank=True, related_name="acoes_administrativas"
    )
    cliente = models.ForeignKey(
        "contas.PerfilCliente", on_delete=models.PROTECT, null=True, blank=True, related_name="acoes_administrativas"
    )
    # Recusar (o fornecedor vê, A7) e recusar mudança (o dono vê, C16) exigem
    # motivo — CHECK `acao_administrativa_motivo`. BLOQUEAR está no CHECK só como
    # espaço do step 2, que decide a regra do motivo dele (e a LGPD do texto).
    motivo = models.TextField(blank=True)

    # §16.1 — a tela do dono (T-070, T-071) lê o histórico por `.para(membro)`.
    # O filtro pela empresa do fornecedor já descarta as linhas de cliente
    # (BLOQUEAR/DESBLOQUEAR, cujo motivo só a equipe vê — D19).
    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "ação administrativa"
        verbose_name_plural = "ações administrativas"
        ordering = ["-criado_em", "-id"]
        indexes = [
            models.Index(fields=["fornecedor", "-criado_em"], name="acao_adm_fornecedor_idx"),
            models.Index(fields=["cliente", "-criado_em"], name="acao_adm_cliente_idx"),
        ]
        # Literais, e não `Acao`: o `Meta` aninhado não enxerga o corpo da classe.
        constraints = [
            # Ação de cliente tem cliente; as outras, fornecedor — e nunca os dois.
            models.CheckConstraint(
                condition=Q(acao__in=["BLOQUEAR", "DESBLOQUEAR"], cliente__isnull=False, fornecedor__isnull=True)
                | (
                    ~Q(acao__in=["BLOQUEAR", "DESBLOQUEAR"])
                    & Q(fornecedor__isnull=False, cliente__isnull=True)
                ),
                name="acao_administrativa_um_alvo",
                violation_error_message="Ação de cliente tem o cliente como alvo; as outras, o fornecedor.",
            ),
            models.CheckConstraint(
                condition=Q(acao__in=["APROVAR_MUDANCA", "RECUSAR_MUDANCA"], mudanca__isnull=False)
                | (~Q(acao__in=["APROVAR_MUDANCA", "RECUSAR_MUDANCA"]) & Q(mudanca__isnull=True)),
                name="acao_administrativa_mudanca_so_em_mudanca",
                violation_error_message="Só aprovar ou recusar mudança diz qual mudança foi.",
            ),
            models.CheckConstraint(
                condition=~Q(acao__in=["RECUSAR", "RECUSAR_MUDANCA", "BLOQUEAR"]) | ~Q(motivo=""),
                name="acao_administrativa_motivo",
                violation_error_message="Recusar e bloquear exigem motivo.",
            ),
        ]

    def __str__(self):
        alvo = self.fornecedor if self.fornecedor_id else self.cliente
        return f"{self.get_acao_display()} · {alvo}"
