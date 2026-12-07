from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q, Value
from django.db.models.functions import Mod
from django.db.models.lookups import Exact

from nucleo.managers import QuerySetComFornecedorComoDono, QuerySetDoFornecedor
from nucleo.models import ModeloBase
from regioes.model_fields import CampoCep

# §3.5.1 — passo da grade, em minutos, e o ÚNICO nome dela (E3.x2): os CHECKs
# em segundos e o passo em timedelta de `agendamentos` derivam daqui.
# Estrutura, não parâmetro de negócio (§4.12). Mora em `fornecedores` para não
# inverter a dependência (agendamentos importa fornecedores, nunca o contrário).
MINUTOS_DA_GRADE = 30


class Empresa(ModeloBase):
    """A pessoa jurídica — o CNPJ (§3.9.1). Quem assina o contrato, recebe o
    dinheiro e tem a subconta no gateway."""

    razao_social = models.CharField(max_length=200)
    cnpj = models.CharField(max_length=14, unique=True)
    # NULO — o ponto 5 (gateway) não fechou. §1.1: adia a funcionalidade, nunca
    # o espaço no modelo.
    subconta_gateway_id = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        verbose_name_plural = "empresas"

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
    # Desativar é a operação real (§13.8); apagar nunca acontece em produção.
    ativo = models.BooleanField(default=True)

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
    # Coordenada exata do fornecedor (Mapbox Permanent, §3.8.5) — não
    # integrado ainda, fica nulo até lá.
    endereco_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    endereco_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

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
    # Soma na antecedência mínima de quem pede taxi dog (§3.5.7) — por isso
    # oferecer exige o campo preenchido.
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
            # §3.9.2, §3.5.7 — só o Pet Shop oferece (no móvel a van é o pet shop), e
            # quem oferece tem o deslocamento médio que soma na antecedência.
            models.CheckConstraint(
                condition=Q(taxi_dog_modo="NAO_OFERECE")
                | Q(tipo="FIXO", deslocamento_medio_minutos__isnull=False),
                name="fornecedor_taxi_dog_so_no_fixo_com_deslocamento",
                violation_error_message="Taxi dog só no Pet Shop, e com o deslocamento médio preenchido.",
            ),
        ]

    def clean(self):
        super().clean()
        if self.tipo == self.Tipo.MOVEL and self.duracao_vaga_minutos is None:
            raise ValidationError(
                {"duracao_vaga_minutos": "Fornecedor móvel precisa da duração da vaga — é o teto das vagas (§3.5.5.6)."}
            )
        self._clean_taxi_dog()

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
        eh_novo = self._state.adding
        super().save(*args, **kwargs)
        if eh_novo:
            # Import local: services importa models (Fornecedor, PoliticaCondicao),
            # o inverso fecharia o ciclo. Fica no save(), não só no Admin, porque
            # o invariante do §4.9 (nunca linha ausente) não pode depender de
            # quem criou o Fornecedor — Admin, ORM direto ou fixture de teste.
            from .services import criar_politicas_condicao_padrao

            criar_politicas_condicao_padrao(self)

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

    def __str__(self):
        return self.apelido


class Profissional(ModeloBase):
    """Pessoa vinculada ao fornecedor — função exclusiva, nunca as duas
    (§3.2). Sem login no MVP: `user` fica nulo (§8.3)."""

    class Funcao(models.TextChoices):
        ATENDE = "ATENDE", "Atende"
        DIRIGE = "DIRIGE", "Dirige"

    # PROTECT pelo mesmo motivo de Van: Agendamento.profissional é registro
    # histórico de quem executou (§3.2).
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="profissionais")
    nome = models.CharField(max_length=150)
    ativo = models.BooleanField(default=True)
    funcao = models.CharField(max_length=6, choices=Funcao.choices)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="profissionais",
    )

    objects = QuerySetComFornecedorComoDono.as_manager()

    def __str__(self):
        return self.nome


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
