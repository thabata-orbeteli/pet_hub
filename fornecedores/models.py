from django.conf import settings
from django.db import models

from nucleo.managers import QuerySetComFornecedorComoDono, QuerySetDoFornecedor
from nucleo.models import ModeloBase
from regioes.model_fields import CampoCep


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
    deslocamento_medio_minutos = models.PositiveIntegerField(null=True, blank=True)
    teto_tempo_fora_minutos = models.PositiveIntegerField(null=True, blank=True)
    # Duração do agendamento (§3.4.3) — os dois tipos.
    buffer_minutos = models.PositiveIntegerField(default=0)
    # Teto de vagas simultâneas (§3.5.5.6) — só relevante para MOVEL.
    duracao_vaga_minutos = models.PositiveIntegerField(null=True, blank=True)

    objects = QuerySetDoFornecedor.as_manager()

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
