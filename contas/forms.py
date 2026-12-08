"""O formulário de endereço do tutor (T-062) — o MESMO no carrinho e em
`/conta/enderecos/` (`docs/arch/telas.md` §17.11.2, §17.11.8).

Só tamanho e formato. A regra — número `S/N`, rua e bairro que faltam, bairro da
lista oferecida, o padrão — é de `contas.services.salvar_endereco`.
"""

from django import forms

from .models import Endereco

# "Salvar como" (`marca-identidade.md` §6.7): o apelido gravado é o rótulo; "Outro"
# grava o "Nome do endereço" que o tutor deu.
SALVAR_COMO = (("casa", "Casa"), ("trabalho", "Trabalho"), ("outro", "Outro"))
APELIDOS = {valor: rotulo for valor, rotulo in SALVAR_COMO if valor != "outro"}


def _tamanho(campo):
    return Endereco._meta.get_field(campo).max_length


class FormularioEndereco(forms.Form):
    """O segundo passo do formulário, depois do CEP. O CEP vem junto, escondido,
    e é consultado de novo pelo servidor: nada do que o navegador manda decide a
    região."""

    cep = forms.CharField(max_length=9)
    logradouro = forms.CharField(max_length=_tamanho("logradouro"), required=False)
    bairro = forms.CharField(max_length=64, required=False)
    numero = forms.CharField(max_length=_tamanho("numero"), required=False, strip=False)
    complemento = forms.CharField(max_length=_tamanho("complemento"), required=False)
    salvar_como = forms.ChoiceField(choices=SALVAR_COMO, required=False)
    nome = forms.CharField(max_length=_tamanho("apelido"), required=False)

    @property
    def apelido(self):
        """Casa · Trabalho · o nome de "Outro"; vazio quando nada foi escolhido."""
        salvar_como = self.cleaned_data.get("salvar_como")
        if salvar_como == "outro":
            return self.cleaned_data.get("nome", "").strip()
        return APELIDOS.get(salvar_como, "")


def salvar_como_do_apelido(apelido):
    """O inverso, para abrir a edição: `(salvar_como, nome)`."""
    for valor, rotulo in APELIDOS.items():
        if apelido == rotulo:
            return valor, ""
    return ("outro", apelido) if apelido else ("", "")
