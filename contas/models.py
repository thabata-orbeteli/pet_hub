import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloBase, ModeloImutavel
from regioes.model_fields import CampoCep

# T-042 (Dúvida 3, decisão da Thábata, 14/12/2026): a conta excluída fica com um nome de
# usuário neutro (`agendamentos.services.exclusao_de_conta`) e aparece ao pet shop assim.
PREFIXO_CONTA_EXCLUIDA = "conta-excluida-"
NOME_CONTA_EXCLUIDA = "Conta excluída"


class Usuario(AbstractUser):
    # T-014 (regra da T-081, `architecture.md` §4.2): o identificador público do login —
    # é ele que vai no link de recuperação de senha, nunca a PK sequencial. O `Usuario`
    # herda do `AbstractUser`, não do `ModeloBase`, por isso o campo é próprio; mesma
    # definição do `ModeloBase.uuid`. Também serve à T-076 (logins da equipe).
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    @property
    def conta_excluida(self):
        """A conta foi anonimizada pela exclusão (§16.4): inativa e com o nome neutro."""
        return not self.is_active and self.username.startswith(PREFIXO_CONTA_EXCLUIDA)

    def nome_de_exibicao(self):
        """Como o painel mostra esta pessoa: o nome, ou o login quando não há nome — e
        *"Conta excluída"*, nunca o `conta-excluida-…` (T-042, Dúvida 3)."""
        if self.conta_excluida:
            return NOME_CONTA_EXCLUIDA
        return self.get_full_name() or self.get_username()

    def primeiro_nome_de_exibicao(self):
        """O primeiro nome, sem artigo (`marca-identidade.md` §7.2), com a mesma regra
        da conta excluída de `nome_de_exibicao`."""
        if self.conta_excluida:
            return NOME_CONTA_EXCLUIDA
        return self.first_name or self.nome_de_exibicao()

    class Meta(AbstractUser.Meta):
        constraints = [
            # T-014 (`docs/arch/telas.md` §17.11.8): o e-mail é a porta da recuperação de
            # senha — dois donos do mesmo e-mail e o link iria para os dois. Sem diferença
            # de maiúsculas, e só onde há e-mail: o login da equipe (`OPERADOR`) não tem
            # (§17.11.19 item 27). Índice parcial com o mesmo `WHERE` (migration-segura).
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="usuario_email_unico",
            ),
        ]


class PerfilCliente(ModeloBase):
    """Dados de quem contrata (§3.1). Orçamento fechado de campos (§4.10):
    `User` já cobre nome e e-mail. `telefone` é o único campo próprio porque
    é o canal inteiro do motor de notificação (M1–M4, chamada de taxi dog,
    chamada da fila) — sem ele nenhuma mensagem sai."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_cliente")
    # Só dígitos, DDD + 9 + oito números (`contas.conta_tutor.normalizar_celular`).
    telefone = models.CharField(max_length=20)

    class Meta:
        verbose_name = "tutor"
        verbose_name_plural = "tutores"
        constraints = [
            # T-014: uma conta por celular, sem exceção (§17.11.8) — a corrida de dois
            # cadastros pega aqui; o serviço confere antes para dar a mensagem certa.
            # T-042 (A31): só onde HÁ celular, como o e-mail do `Usuario` — a conta
            # excluída fica com `telefone=""` (§16.4), e a segunda conta anonimizada
            # colidiria com a primeira. Nunca um telefone falso no lugar de apagar.
            # Índice parcial com o mesmo `WHERE` (migration-segura).
            models.UniqueConstraint(
                fields=["telefone"],
                condition=~models.Q(telefone=""),
                name="perfil_cliente_telefone_unico",
            ),
        ]

    def __str__(self):
        return self.user.nome_de_exibicao()


class Membro(ModeloBase):
    """Vínculo entre `User` e `Empresa` (§3.1). `fornecedor` nulo = acesso a
    todas as unidades."""

    class Papel(models.TextChoices):
        DONO = "DONO", "Dono"
        OPERADOR = "OPERADOR", "Operador"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membros")
    empresa = models.ForeignKey("fornecedores.Empresa", on_delete=models.CASCADE, related_name="membros")
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="membros",
    )
    papel = models.CharField(max_length=8, choices=Papel.choices)

    objects = QuerySetComDono.as_manager()

    class Meta:
        verbose_name = "membro da equipe"
        verbose_name_plural = "membros da equipe"
        constraints = [
            models.UniqueConstraint(fields=["user", "empresa"], name="membro_unico_por_user_empresa"),
        ]

    def __str__(self):
        return f"{self.user} @ {self.empresa} ({self.papel})"


# §3.8.4 — o Admin e o serviço usam a mesma (G39 (b)).
MENSAGEM_NUMERO_OBRIGATORIO = "Informe o número do endereço. Se não tiver, use S/N."


def numero_preenchido(numero):
    """§3.8.4 — endereço sem número é `S/N`, nunca vazio: a van precisa achar a casa,
    e o snapshot da reserva recusa `''` no banco. Vazio ou só espaços é recusado."""
    return bool(numero and numero.strip())


class Endereco(ModeloBase):
    """Coleção do cliente (casa, trabalho) — §3.8.4. É o dado mais sensível
    do sistema (§16.3); a reserva guarda snapshot, nunca lê esta linha
    depois do fato (§4.7)."""

    # CASCADE: a reserva guarda snapshot do endereço (§3.6.10) — o histórico
    # não depende da linha viva.
    cliente = models.ForeignKey(PerfilCliente, on_delete=models.CASCADE, related_name="enderecos")
    cep = CampoCep()
    logradouro = models.CharField(max_length=200)
    numero = models.CharField(max_length=20)
    complemento = models.CharField(max_length=100, blank=True)
    # Texto, nunca FK (§3.8.4) — o ViaCEP devolve bairro vazio em cidade sem
    # codificação por logradouro, e não é usado para resolver região.
    bairro_texto = models.CharField(max_length=100, blank=True)
    # Derivada do CEP (regioes.services). NULA quando o CEP não cai em
    # nenhuma região curada — o cadastro do endereço não pode falhar por
    # isso, só significa que a plataforma não promete fornecedor ali (§3.8.2).
    regiao = models.ForeignKey(
        "regioes.Regiao",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="enderecos",
    )
    # §3.8.1 (T-062) — a `regiao` veio da escolha do tutor na lista de bairros da
    # cidade, não do ViaCEP (bairro fora da lista curada, vazio, ou ViaCEP fora do
    # ar). Para a montagem do taxi dog (T-030): o dono vê "bairro informado pelo
    # cliente". *"Meu bairro não está na lista"* NÃO grava a marca — fica a cidade.
    bairro_escolhido_pelo_tutor = models.BooleanField(default=False)
    # "Casa", "Trabalho" ou o nome que o tutor deu em "Outro"; vazio é sem apelido.
    apelido = models.CharField(max_length=50, blank=True)
    # O primeiro endereço salvo vira o padrão; a regra é de `contas.services`
    # (§3.8.4, `docs/arch/telas.md` §17.11.8).
    padrao = models.BooleanField(default=False)
    # NULOS no MVP — o sistema usa o centroide da região, nunca a coordenada
    # real do cliente (§16.3, §3.8.5).
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        verbose_name = "endereço"
        verbose_name_plural = "endereços"
        constraints = [
            # Índice parcial (skill migration-segura) — só um padrão por
            # cliente. NÃO é DEFERRABLE: trocar o padrão é duas instruções
            # (tira o antigo, depois marca o novo), nunca os dois `True` ao
            # mesmo tempo na mesma transação — diferente da agenda, que troca
            # dois recursos numa escrita só.
            models.UniqueConstraint(
                fields=["cliente"],
                condition=models.Q(padrao=True),
                name="endereco_padrao_unico_por_cliente",
            ),
        ]

    def __str__(self):
        return f"{self.logradouro}, {self.numero}"

    def clean(self):
        """G39 (b), `architecture.md` §4.1.1: o número é regra da própria linha, sem
        consulta — mora aqui. O Admin herda pelo `full_clean()`; o serviço chama este
        mesmo `clean()` (`contas.services.validar_numero`), porque o `save()` não roda."""
        super().clean()
        if not numero_preenchido(self.numero):
            raise ValidationError({"numero": MENSAGEM_NUMERO_OBRIGATORIO})

    @property
    def cidade(self):
        """A cidade do endereço — a região, ou o pai dela quando é bairro. `None`
        sem região (CEP fora das regiões curadas, anterior à T-062)."""
        if self.regiao is None:
            return None
        return self.regiao.pai if self.regiao.pai_id is not None else self.regiao


class ContadorDeTentativas(ModeloBase):
    """O limite de tentativas (T-041, `docs/arch/seguranca-lgpd.md` §16.6, G52): uma linha
    por rota, chave e janela, com quantas tentativas já vieram. O incremento é um
    `INSERT … ON CONFLICT … DO UPDATE` só (`contas.limites`) — atômico no banco, sem
    Redis e sem dependência nova (decisão da Thábata, 13/12/2026).

    ⚠️ **Sem dado pessoal em claro** (§16.3): a `chave` é um HMAC (com a `SECRET_KEY`)
    do IP, do celular/e-mail digitado ou do login — dá para contar, não para ler. As
    linhas velhas saem na limpeza diária do worker (`contas.limites.limpar_contadores`).
    Não é histórico de ninguém: apagar não perde nada."""

    rota = models.CharField(max_length=20)
    chave = models.CharField(max_length=64)
    janela_inicio = models.DateTimeField()
    contagem = models.PositiveIntegerField(default=1)

    class Meta:
        verbose_name = "contador de tentativas"
        verbose_name_plural = "contadores de tentativas"
        constraints = [
            # O alvo do ON CONFLICT: o incremento depende dele para ser atômico.
            models.UniqueConstraint(fields=["rota", "chave", "janela_inicio"], name="contador_tentativas_unico"),
        ]
        indexes = [
            # A limpeza apaga "janela_inicio < X".
            models.Index(fields=["janela_inicio"], name="contador_tentativas_janela"),
        ]

    def __str__(self):
        return f"{self.rota} · {self.contagem} desde {self.janela_inicio:%d/%m %H:%M}"


# ─── Documentos legais e aceite (T-079 · `docs/arch/modelagem-dados.md` §3.1.1) ───


class DocumentoLegal(ModeloImutavel):
    """A identidade de uma versão de um documento legal. **O texto fica no repositório**
    (`templates/legal/versoes/`), num template por versão; o banco guarda só o tipo, a
    versão, o hash do texto e desde quando vale. Publicar versão nova é um PR
    (`contas/documentos_legais.py`).

    `ModeloImutavel` (sem `atualizado_em`): a linha nasce do registro do código e nunca
    muda — o hash é o que prova que o texto aceito é o do repositório."""

    class Tipo(models.TextChoices):
        TERMOS_USO = "TERMOS_USO", "Termos de uso"
        TERMOS_PET_SHOP = "TERMOS_PET_SHOP", "Termos para pet shops"
        POLITICA_PRIVACIDADE = "POLITICA_PRIVACIDADE", "Política de privacidade"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    versao = models.PositiveIntegerField()
    hash = models.CharField(max_length=64, help_text="SHA-256 do template da versão com os valores dos marcadores.")
    vigente_desde = models.DateTimeField()

    class Meta:
        verbose_name = "documento legal"
        verbose_name_plural = "documentos legais"
        constraints = [
            models.UniqueConstraint(fields=["tipo", "versao"], name="documento_legal_unico_por_tipo_versao"),
            models.CheckConstraint(condition=models.Q(versao__gte=1), name="documento_legal_versao_positiva"),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} · versão {self.versao}"


class AceiteDocumento(ModeloImutavel):
    """Quem aceitou qual versão. **Só de inserção** — aceite não se edita nem se apaga;
    quem recusa é o banco (trigger da `contas/0013`), como o `AgendamentoEvento`.

    Termos de uso e política: **da pessoa** (`empresa` nula, único por usuário e
    documento). Termos para pet shops: **da empresa**, por um dono — `usuario` é o dono
    que clicou, a prova de quem representou a empresa (único por empresa e documento).
    Qual tipo leva empresa é regra do serviço (`documentos_legais.aceitar`): a regra cruza
    duas tabelas e não cabe num CHECK."""

    # PROTECT: a exclusão de conta anonimiza o usuário (§16.4.1), nunca o apaga — e o
    # aceite é a prova do que foi combinado.
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="aceites")
    documento = models.ForeignKey(DocumentoLegal, on_delete=models.PROTECT, related_name="aceites")
    empresa = models.ForeignKey(
        "fornecedores.Empresa", on_delete=models.PROTECT, null=True, blank=True, related_name="aceites"
    )
    aceito_em = models.DateTimeField()

    class Meta:
        verbose_name = "aceite de documento"
        verbose_name_plural = "aceites de documentos"
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "documento"],
                condition=models.Q(empresa__isnull=True),
                name="aceite_unico_da_pessoa",
            ),
            models.UniqueConstraint(
                fields=["empresa", "documento"],
                condition=models.Q(empresa__isnull=False),
                name="aceite_unico_da_empresa",
            ),
        ]

    def __str__(self):
        return f"{self.usuario} aceitou {self.documento}"
