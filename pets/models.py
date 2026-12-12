from django.db import models

from nucleo.models import ModeloBase


class Especie(models.TextChoices):
    CAO = "CAO", "Cão"
    GATO = "GATO", "Gato"


class Sexo(models.TextChoices):
    """§3.3 — só para o texto falar "o Thor" / "a Mel". Não entra em preço,
    serviço, condição nem agenda. O "não informado" não é um valor: é `NULL` no
    `Pet.sexo` (três estados, §4.9)."""

    MACHO = "MACHO", "Macho"
    FEMEA = "FEMEA", "Fêmea"


class Pelagem(models.TextChoices):
    """`docs/catalogo-servicos.md` §3 — a pelagem determina QUAIS serviços
    existem, não só o preço. Gato usa apenas CURTO e LONGO (§3.6)."""

    CURTO = "CURTO", "Curto"
    DUPLO = "DUPLO", "Duplo"
    LONGO = "LONGO", "Longo"
    ENCARACOLADO = "ENCARACOLADO", "Encaracolado"
    DURO = "DURO", "Duro (arame)"


class Porte(models.TextChoices):
    """`docs/catalogo-servicos.md` §2 — cão usa os cinco, gato usa PEQUENO,
    MEDIO e GRANDE. O mesmo rótulo vale pesos diferentes em cada espécie
    (PEQUENO de gato é [0,4), de cão é [5,10)), por isso a espécie entra na
    chave da célula de preço (§3.4.2)."""

    MINI = "MINI", "Mini"
    PEQUENO = "PEQUENO", "Pequeno"
    MEDIO = "MEDIO", "Médio"
    GRANDE = "GRANDE", "Grande"
    GIGANTE = "GIGANTE", "Gigante"


# Régua própria do gato (`catalogo-servicos.md` §2.2, §3.6) — fonte única para
# a constraint C1/C2 de PrecoServico e para a validação na porta de
# gerar_matriz (docs/arch/modelagem-dados.md §3.4). Cão usa a régua cheia dos dois enums.
PORTES_POR_ESPECIE = {
    Especie.CAO: [Porte.MINI, Porte.PEQUENO, Porte.MEDIO, Porte.GRANDE, Porte.GIGANTE],
    Especie.GATO: [Porte.PEQUENO, Porte.MEDIO, Porte.GRANDE],
}

PELAGENS_POR_ESPECIE = {
    Especie.CAO: [Pelagem.CURTO, Pelagem.DUPLO, Pelagem.LONGO, Pelagem.ENCARACOLADO, Pelagem.DURO],
    Especie.GATO: [Pelagem.CURTO, Pelagem.LONGO],
}


class Raca(ModeloBase):
    """Tabela FECHADA, curada pela plataforma (§3.3) — com SRD e Outro.

    `pelagem_sugerida` nula significa "a plataforma não arrisca um palpite":
    é o caso de SRD (a pelagem do vira-lata varia demais) e de Outro. Como a
    pelagem decide quais serviços existem, um padrão errado esconderia serviço
    que devia aparecer — melhor pedir ao tutor.
    """

    nome = models.CharField(max_length=80)
    especie = models.CharField(max_length=4, choices=Especie.choices)
    pelagem_sugerida = models.CharField(max_length=12, choices=Pelagem.choices, null=True, blank=True)
    # Desativar é a operação real; apagar raça referenciada por pet não acontece.
    ativa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "raça"
        verbose_name_plural = "raças"
        constraints = [
            models.UniqueConstraint(fields=["nome", "especie"], name="raca_unica_por_especie"),
        ]
        ordering = ["especie", "nome"]

    def __str__(self):
        return f"{self.nome} ({self.get_especie_display()})"


class CondicaoPet(ModeloBase):
    """§3.3.1 — as três condições que fazem o atendimento levar mais tempo e
    que o fornecedor pode recusar. `IDOSO` é derivado da data de nascimento
    (§3.3.2); as outras duas vêm de flag no perfil do pet."""

    class Slug(models.TextChoices):
        AGRESSIVO = "AGRESSIVO", "Agressivo"
        IDOSO = "IDOSO", "Idoso"
        NECESSIDADES_ESPECIAIS = "NECESSIDADES_ESPECIAIS", "Necessidades especiais"

    slug = models.CharField(max_length=22, choices=Slug.choices, unique=True)
    nome = models.CharField(max_length=50)

    class Meta:
        verbose_name = "condição do pet"
        verbose_name_plural = "condições do pet"

    def __str__(self):
        return self.nome


class QuerySetDoPet(models.QuerySet):
    """`vivos()` é o que aparece para agendar (busca, carrinho, reserva) e em Meus
    pets; `falecidos()` é o *"Histórico"* de Minha conta (T-063,
    `docs/arch/modelagem-dados.md` §3.3). O pet nunca é apagado: o histórico de
    atendimentos continua apontando para a mesma linha."""

    def vivos(self):
        return self.filter(falecido_em__isnull=True)

    def falecidos(self):
        return self.filter(falecido_em__isnull=False)


class Pet(ModeloBase):
    """§3.3 — pede-se o PESO, não o porte, e a DATA DE NASCIMENTO, nunca a
    idade em número: onde o preço deriva de dado declarado, pede-se o insumo,
    nunca o resultado (§4.11)."""

    # CASCADE, igual ao contas.Endereco: a reserva guarda snapshot do que
    # importa (§4.7), o histórico não depende da linha viva.
    cliente = models.ForeignKey("contas.PerfilCliente", on_delete=models.CASCADE, related_name="pets")
    nome = models.CharField(max_length=80)
    especie = models.CharField(max_length=4, choices=Especie.choices)
    # PROTECT: raça sai de circulação por `ativa=False`, nunca por DELETE.
    raca = models.ForeignKey(Raca, on_delete=models.PROTECT, related_name="pets")
    # Nulo = não informado (§4.9): o texto fica sem artigo ("Só Thor"), nunca um
    # palpite. Sem default e sem CHECK, como `especie` e `pelagem` — quem
    # denuncia valor impossível é o filtro `artigo`, na tela.
    sexo = models.CharField(max_length=5, choices=Sexo.choices, null=True, blank=True)

    peso_kg = models.DecimalField(max_digits=5, decimal_places=2)
    # DERIVADO de (especie, peso_kg) e ARMAZENADO — recalculado no save().
    # Só muda quando alguém salva um peso novo, então congelar é seguro (§4.7).
    # O contrário de IDOSO, que muda sozinho com o tempo e por isso é lido, não
    # guardado (§4.23).
    porte = models.CharField(max_length=7, choices=Porte.choices)
    # Sugerida pela raça no cadastro, corrigível pelo tutor a qualquer momento —
    # por isso o save() NÃO a recalcula.
    pelagem = models.CharField(max_length=12, choices=Pelagem.choices)
    data_nascimento = models.DateField()

    castrado = models.BooleanField(default=False)
    acostumado_banho = models.BooleanField(default=False)
    # Flags → condições do pet (§3.3.1).
    agressivo = models.BooleanField(default=False)
    necessidades_especiais = models.BooleanField(default=False)
    # Texto livre que COMPLEMENTA a flag, nunca a substitui (§3.3).
    problema_saude = models.TextField(blank=True)
    observacoes_permanentes = models.TextField(blank=True)
    # T-063 (§3.3, decisão de 09/12/2026): quando o tutor (ou a equipe, no Admin)
    # informou que o pet faleceu. Nulo = vivo; "Desfazer" volta a nulo. Sem status
    # novo no `Pet` nem no `Agendamento` — quem grava e limpa é
    # `agendamentos.services.pet_que_faleceu`, que cancela as reservas futuras junto.
    falecido_em = models.DateTimeField(null=True, blank=True)

    objects = QuerySetDoPet.as_manager()

    def save(self, *args, **kwargs):
        # Import local: services importa models, e o inverso fecharia o ciclo.
        from .services import derivar_porte

        self.porte = derivar_porte(self.especie, self.peso_kg)
        # "Não informado" tem UMA representação: NULL. `criar_pet`, o Admin e o seed
        # passam por aqui, então `""` nunca chega ao banco por eles (§4.9).
        if self.sexo == "":
            self.sexo = None
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = "pet"
        verbose_name_plural = "pets"

    def __str__(self):
        return self.nome


class FaixaPesoPorte(ModeloBase):
    """Tabela semente VERSIONADA (G8) — recalibrar gera linha nova, nunca
    edita a vigente: a faixa antiga precisa continuar existindo para explicar
    por que a classificação de um pet mudou.

    ⚠️ Intervalo MEIO-ABERTO: `peso_min_kg` inclusivo, `peso_max_kg`
    EXCLUSIVO, nulo = sem teto. Vale nas cinco faixas, sem exceção na última —
    regra com exceção é onde nasce o bug, e aqui o bug mudaria o preço do
    atendimento. 9,99 é PEQUENO; 10,00 é MEDIO.
    """

    especie = models.CharField(max_length=4, choices=Especie.choices)
    porte = models.CharField(max_length=7, choices=Porte.choices)
    peso_min_kg = models.DecimalField(max_digits=5, decimal_places=2)
    peso_max_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    vigencia_inicio = models.DateField()
    vigencia_fim = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "faixa de peso por porte"
        verbose_name_plural = "faixas de peso por porte"
        constraints = [
            # Índice PARCIAL porque a regra é parcial: só uma faixa VIGENTE por
            # espécie+porte. As encerradas (vigencia_fim preenchida) podem se
            # repetir à vontade — é o histórico. NÃO é DEFERRABLE: não há
            # remanejo aqui, e DEFERRABLE sem motivo esconde corrida real.
            models.UniqueConstraint(
                fields=["especie", "porte"],
                condition=models.Q(vigencia_fim__isnull=True),
                name="faixa_peso_porte_vigente_unica",
            ),
        ]
        ordering = ["especie", "peso_min_kg"]

    def __str__(self):
        teto = "∞" if self.peso_max_kg is None else f"{self.peso_max_kg}"
        return f"{self.especie} · {self.porte} [{self.peso_min_kg}, {teto})"


class IdadeIdosoPorPorte(ModeloBase):
    """§3.3.2 — a AAHA define sênior como os últimos 25% da expectativa de
    vida, que cai conforme o porte; esta tabela é a tradução operacional,
    versionada como as faixas de peso (G8).

    ⚠️ MINI, PEQUENO e MEDIO coincidirem em 10 anos é INTENCIONAL e validado
    clinicamente — Thábata, médica-veterinária, 12/09/2026. São cinco linhas de
    cão com três degraus (10 · 8 · 7). E o gato dá 10 nos três portes porque a
    idade de idoso do gato não varia por porte (AAFP).
    """

    especie = models.CharField(max_length=4, choices=Especie.choices)
    porte = models.CharField(max_length=7, choices=Porte.choices)
    idade_anos = models.PositiveSmallIntegerField()
    vigencia_inicio = models.DateField()
    vigencia_fim = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "idade de idoso por porte"
        verbose_name_plural = "idades de idoso por porte"
        constraints = [
            models.UniqueConstraint(
                fields=["especie", "porte"],
                condition=models.Q(vigencia_fim__isnull=True),
                name="idade_idoso_por_porte_vigente_unica",
            ),
        ]
        ordering = ["especie", "porte"]

    def __str__(self):
        return f"{self.especie} · {self.porte} → {self.idade_anos} anos"
