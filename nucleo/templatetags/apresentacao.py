"""Filtros de apresentação (E3.5 C1, §17) — funções puras, sem regra de domínio.

Guardam as regras de tela do §4.18 que passam num domínio perfeito e só
aparecem no olho: "Incluso" em vez de "R$ 0,00", faixa de ~10 min em vez de
minuto cravado. Estado que o domínio garante impossível (CHECK do
`ItemAgendamento`, §3.4.9) levanta `ValueError` em vez de virar texto — falha
barulhenta (§4.23), nunca um "R$ 0,00" em silêncio.
"""

import datetime
import decimal

from django import template

from catalogo.models import PrecoServico
from nucleo.parametros import parametro
from nucleo.tempo import fuso_parede, hoje_parede, hora_parede
from pets.models import Sexo
from pets.services import preposicao_de

register = template.Library()

# `weekday()` começa na segunda. Tabela fixa, sem locale: o texto da tela não
# pode depender de qual `LANGUAGE_CODE` está ligado.
_DIAS_DA_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def _hora(instante):
    return f"{instante.hour}h{instante.minute:02d}"


@register.filter
def reais(centavos):
    """`123450` → `"R$ 1.234,50"`. Negativo é recusado: `divmod` daria
    `"R$ -1,99"` em silêncio, e o formato do negativo é decisão de quem
    precisar dele (extrato, E5)."""
    if centavos < 0:
        raise ValueError(f"Valor negativo não é formatado aqui: {centavos}.")
    inteiros, resto = divmod(centavos, 100)
    return f"R$ {inteiros:,}".replace(",", ".") + f",{resto:02d}"


@register.filter
def reais_com_sinal(centavos):
    """O resultado do mês pode ser negativo (T-036, mock R1: *"−R$ 500,00"*): o
    sinal de menos tipográfico antes do *"R$"*, nunca o hífen dentro do número."""
    return f"\u2212{reais(-centavos)}" if centavos < 0 else reais(centavos)


@register.filter
def preco_item(linha):
    """Preço de um item do carrinho, a partir do modo EFETIVO (§3.4.9): `INCLUSO`
    → `"Incluso"` (catalogo-servicos §5.3), `COBRADO` → o valor.

    Só aceita os dois estados que `compor()` produz — `(modo = INCLUSO) =
    (preco = 0)`. O resto (COBRADO a 0, INCLUSO com preço — a célula crua de
    `PrecoServico` —, NAO_OFERECE) é bug a montante e levanta."""
    modo, preco = linha.modo, linha.preco_centavos
    if modo == PrecoServico.Modo.INCLUSO and preco == 0:
        return "Incluso"
    if modo == PrecoServico.Modo.COBRADO and preco > 0:
        return reais(preco)
    raise ValueError(f"Item sem preço apresentável: modo={modo}, preco_centavos={preco}.")


@register.filter
def preco_taxi_dog(centavos):
    """O valor do taxi dog (T-011): `0` → `"Incluso"`, nunca `"R$ 0,00"` (§4.18);
    positivo → o valor. `None` é o pet shop que não oferece — quem chegou aqui com
    ele mostraria preço de algo que não existe, então levanta (§4.23)."""
    if centavos is None:
        raise ValueError("Taxi dog sem valor: o pet shop não oferece.")
    return "Incluso" if centavos == 0 else reais(centavos)


@register.filter
def distancia_do_bairro(km):
    """`"~2 km do seu bairro"` — km inteiro, arredondado meio-para-cima; abaixo de 1 km,
    `"menos de 1 km do seu bairro"` (`architecture.md` §4.18, `marca-identidade.md` §6).
    A borda é o valor bruto: 0,99 é "menos de 1 km", nunca "~1 km". O "~" e o "do seu
    bairro" dizem que a conta parte do centroide do bairro, não da casa (§3.8.5).
    `None` é o cartão sem km — quem o mostraria aqui inventaria uma distância."""
    if km is None:
        raise ValueError("Distância sem km: o cartão não mostra a linha.")
    if km < 1:
        return "menos de 1 km do seu bairro"
    inteiro = decimal.Decimal(str(km)).quantize(decimal.Decimal(1), rounding=decimal.ROUND_HALF_UP)
    return f"~{inteiro} km do seu bairro"


@register.filter
def nomes_dos_pets(pets):
    """`"Thor"` · `"Thor e Mel"` · `"Thor, Mel e Lulu"` — a linha dos pets que o
    total separa do taxi dog (§4.20)."""
    nomes = [pet.nome for pet in pets]
    if len(nomes) <= 1:
        return "".join(nomes)
    return f"{', '.join(nomes[:-1])} e {nomes[-1]}"


@register.filter
def nome_do_endereco(endereco):
    """`"Casa"` — o apelido; sem apelido, `"Rua do Tutor, 10"`. É como o tutor
    reconhece o próprio endereço nas frases do taxi dog."""
    return endereco.apelido or f"{endereco.logradouro}, {endereco.numero}"


@register.filter
def endereco_curto(endereco):
    """`"Casa · Rua do Tutor, 10"` — apelido (se houver) e rua com número: onde o
    taxi dog busca, no carrinho e no confirmar."""
    rua = f"{endereco.logradouro}, {endereco.numero}"
    return f"{endereco.apelido} · {rua}" if endereco.apelido else rua


@register.filter
def faixa_horario(inicio):
    """`15h00–15h10` — o início vira faixa de `FAIXA_HORARIO_MINUTOS`, em hora
    de PAREDE (§4.3, §4.18). Hora sem zero à esquerda, como `hora_parede`.

    Datetime naive é recusado: `astimezone` assumiria o fuso da MÁQUINA, e o CI
    em UTC mostraria hora diferente do notebook em São Paulo."""
    if inicio.tzinfo is None:
        raise ValueError("faixa_horario exige datetime com fuso (aware).")
    local = inicio.astimezone(fuso_parede())
    fim = local + datetime.timedelta(minutes=parametro("FAIXA_HORARIO_MINUTOS"))
    return f"{_hora(local)}–{_hora(fim)}"


@register.filter
def entre(inicio):
    """`entre 14h e 14h10` — a mesma faixa de `faixa_horario`, no texto de Meus
    agendamentos (`tutor-agendamentos.html` A, B; `marca-identidade.md` §6.7:
    "entre {hora_inicio} e {hora_fim}"). Naive é recusado pelo mesmo motivo."""
    if inicio.tzinfo is None:
        raise ValueError("entre exige datetime com fuso (aware).")
    fim = inicio + datetime.timedelta(minutes=parametro("FAIXA_HORARIO_MINUTOS"))
    return f"entre {hora_parede(inicio)} e {hora_parede(fim)}"


@register.filter
def ate_o_dia(instante):
    """`terça, 17/11, às 10h` — o prazo de "Você pode cancelar sem custo até …"
    (`marca-identidade.md` §6.3, `tutor-agendamentos.html` B), em hora de parede,
    sempre com a data. Naive é recusado."""
    if instante.tzinfo is None:
        raise ValueError("ate_o_dia exige datetime com fuso (aware).")
    local = instante.astimezone(fuso_parede())
    return f"{dia(local.date())}, às {hora_parede(instante)}"


@register.filter
def artigo(pet):
    """`"o"` (macho), `"a"` (fêmea) ou `""` (não informado) — para o texto falar
    "o Thor" / "a Mel". Sexo nulo é SEM artigo: nunca um palpite (§4.9).

    Só lê `pet.sexo`. Qualquer outro valor — inclusive `""`, que `Pet.save()` já
    normaliza para `None` — é bug a montante e levanta, como os demais filtros:
    o banco não tem CHECK de choices, então quem denuncia é a tela (§4.23)."""
    if pet.sexo is None:
        return ""
    if pet.sexo == Sexo.MACHO:
        return "o"
    if pet.sexo == Sexo.FEMEA:
        return "a"
    raise ValueError(f"Sexo do pet fora da lista: {pet.sexo!r}.")


@register.filter
def com_artigo(pet):
    """`"o Thor"` · `"a Mel"` · `"Bolinha"` — o nome com o artigo de `artigo`, sem
    espaço sobrando quando não há. Existe para o template não precisar de `{% if %}`
    em cada lugar que cita o pet."""
    prefixo = artigo(pet)
    return f"{prefixo} {pet.nome}" if prefixo else pet.nome


@register.filter
def com_de(pet):
    """`"do Thor"` · `"da Mel"` · `"de Bolinha"` — o nome com o "de" do artigo de
    `pet.sexo` (`marca-identidade.md` §5.2.1). Mesma regra de `preposicao_de`, a
    que o texto montado no serviço usa."""
    return f"{preposicao_de(pet)} {pet.nome}"


@register.filter
def com_por(pet):
    """`"pelo Thor"` · `"pela Lulu"` · `"por Mel"` — o "por" com o artigo do pet
    (`marca-identidade.md` §5.2.1): *"Sentimos muito pelo Thor."* (§6.9, T-063)."""
    if pet.sexo == Sexo.MACHO:
        return f"pelo {pet.nome}"
    if pet.sexo == Sexo.FEMEA:
        return f"pela {pet.nome}"
    return f"por {pet.nome}"


@register.filter
def ele_ou_ela(pet):
    """`"Ele"` · `"Ela"` · `"Mel"` — o sujeito que retoma o pet no começo da frase
    (*"Ele não tem reservas marcadas."*, §6.9). Sem sexo, o nome: nunca um palpite (§4.9)."""
    if pet.sexo == Sexo.MACHO:
        return "Ele"
    if pet.sexo == Sexo.FEMEA:
        return "Ela"
    return pet.nome


@register.filter
def resumo_do_pet(pet):
    """`"Shih Tzu · 8 kg · pelo longo"` — a linha do pet em Minha conta
    (`conta-tutor.html` 5, T-086). O peso como o tutor escreve (vírgula, sem zero à
    direita); a raça "SRD" como no cadastro, *"Sem raça definida"*."""
    raca = "Sem raça definida" if pet.raca.nome == "SRD" else pet.raca.nome
    peso = format(pet.peso_kg.normalize(), "f").replace(".", ",")
    return f"{raca} · {peso} kg · pelo {pet.get_pelagem_display().lower()}"


def _lista(partes):
    if len(partes) <= 1:
        return "".join(partes)
    return f"{', '.join(partes[:-1])} e {partes[-1]}"


@register.filter
def nomes_com_artigo(pets):
    """`"a Lulu"` · `"a Lulu e a Mel"` · `"o Thor, a Lulu e Mel"` — cada pet com o
    artigo do PRÓPRIO sexo, sem artigo quando não há (`marca-identidade.md` §5.2.1,
    G54; `checkout-pix.html` S10). O começo de frase usa `capfirst`."""
    return _lista([com_artigo(pet) for pet in pets])


@register.filter
def nomes_com_de(pets):
    """`"do Thor"` · `"do Thor e da Lulu"` · `"do Thor, da Lulu e de Mel"` — o título
    do "Confirmado" (`marca-identidade.md` §6.2), cada pet com o seu "de"."""
    return _lista([com_de(pet) for pet in pets])


@register.filter
def dia(data):
    """`quinta, 17/09` — o dia local da grade de horários, sempre com a data
    (o horizonte é de 30 dias). Recebe `date`: um `datetime` é recusado, porque
    o instante UTC de uma noite em São Paulo cai no dia seguinte e `.weekday()`
    responderia o dia errado em silêncio."""
    if isinstance(data, datetime.datetime):
        raise ValueError("dia exige date; converta o instante para o dia local antes.")
    return f"{_DIAS_DA_SEMANA[data.weekday()]}, {data:%d/%m}"


_DIAS_CURTOS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


@register.filter
def dia_curto(data):
    """`ter 22` — o dia na faixa de dias da escolha de horário
    (`marca-identidade.md` §6.8). Mesma recusa de `datetime` que `dia`."""
    if isinstance(data, datetime.datetime):
        raise ValueError("dia_curto exige date; converta o instante para o dia local antes.")
    return f"{_DIAS_CURTOS[data.weekday()]} {data:%d}"


@register.filter
def no_dia(data):
    """`na terça, 22/09` · `no sábado, 26/09` — `dia` com a preposição certa,
    para "Sem vaga {no_dia}"."""
    return f"{'no' if data.weekday() >= 5 else 'na'} {dia(data)}"


@register.filter
def hora(inicio):
    """`14h` · `9h30` — o início no botão do Pet Shop (`marca-identidade.md`
    §6.8: o botão mostra o início, a faixa vai no resumo). Naive é recusado,
    pelo mesmo motivo de `faixa_horario`."""
    if inicio.tzinfo is None:
        raise ValueError("hora exige datetime com fuso (aware).")
    return hora_parede(inicio)


@register.filter
def proxima_vaga(inicio):
    """`terça, 13/10, 14h` — o instante da próxima vaga do móvel, em hora de
    PAREDE (§3.5.5.8, §4.18). Sempre com a data: o horizonte é de 30 dias, e
    "terça, 14h" sozinho seria lido como "esta terça".

    Datetime naive é recusado, pelo mesmo motivo de `faixa_horario`."""
    if inicio.tzinfo is None:
        raise ValueError("proxima_vaga exige datetime com fuso (aware).")
    local = inicio.astimezone(fuso_parede())
    return f"{dia(local.date())}, {hora_parede(inicio)}"


@register.filter
def dia_e_hora(inicio):
    """`qui 19/11 · 15h` — o atendimento numa linha de tabela do Painel da
    equipe (`painel-equipe.html` P3, P6), em hora de PAREDE. Naive é recusado,
    pelo mesmo motivo de `faixa_horario`."""
    if inicio.tzinfo is None:
        raise ValueError("dia_e_hora exige datetime com fuso (aware).")
    local = inicio.astimezone(fuso_parede())
    return f"{_DIAS_CURTOS[local.weekday()]} {local:%d/%m} · {hora_parede(inicio)}"


@register.filter
def telefone(numero):
    """`11988881234` → `(11) 98888-1234`; `1144445555` → `(11) 4444-5555`. O
    `PerfilCliente.telefone` nasce só com dígitos no "Criar conta" (T-014), mas o
    Admin e as linhas antigas não passam por ali: o que não for 10 ou 11 dígitos sai
    como está, nunca adivinhado."""
    digitos = "".join(c for c in numero if c not in " -()")
    if not (digitos.isascii() and digitos.isdigit()) or len(digitos) not in (10, 11):
        return numero
    return f"({digitos[:2]}) {digitos[2:-4]}-{digitos[-4:]}"


@register.filter
def hora_do_dia(hora):
    """`datetime.time` de parede → `15h` · `14h30` — a linha do roteiro e o
    horário da loja (T-023), que não são instante. Instante é `hora`."""
    if isinstance(hora, datetime.datetime) or not isinstance(hora, datetime.time):
        raise ValueError("hora_do_dia exige datetime.time; para instante use `hora`.")
    return f"{hora.hour}h" if hora.minute == 0 else f"{hora.hour}h{hora.minute:02d}"


@register.filter
def quando(instante):
    """`hoje, 11h` · `amanhã, 8h50` · `ontem, 15h` · `domingo, 15/11, 14h` — o dia
    perto de hoje pelo nome, o resto com a data (`agenda-do-dia.html` V1–V8: o prazo
    da devolução e o horário do pet). Hora de parede; naive é recusado."""
    if instante.tzinfo is None:
        raise ValueError("quando exige datetime com fuso (aware).")
    data = instante.astimezone(fuso_parede()).date()
    diferenca = (data - hoje_parede()).days
    nome = {0: "hoje", 1: "amanhã", -1: "ontem"}.get(diferenca)
    return f"{nome or dia(data)}, {hora_parede(instante)}"
