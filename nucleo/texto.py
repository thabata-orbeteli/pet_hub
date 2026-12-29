"""Texto livre que chega de formulário."""


def normalizar_quebras(texto):
    """O navegador conta a quebra de linha como 1 caractere no `maxlength` e a
    envia como CRLF (2): sem normalizar, o limite recusaria o que ele deixou
    digitar."""
    return texto.replace("\r\n", "\n").replace("\r", "\n").strip()
