"""Parâmetros de regra de negócio — §4.12, §10.9 (E2.4).

Registro ÚNICO dos valores que o docs/produto.md chama de "ponto de partida do MVP,
não constante", cada um com a seção do documento que o fecha. Quem usa lê por
`parametro("NOME")` — nunca importa o valor — para que trocar a fonte por uma
tabela editável no Admin (G11) não mexa em quem chama.

Sem override por settings/env (17/09/2026, §10.9): o mesmo valor em teste, dev
e produção; mudar é um commit revisável. Constante de ESTRUTURA (o passo de
30 min da grade, `fornecedores.models.MINUTOS_DA_GRADE`) não é parâmetro e não
mora aqui.
"""

import dataclasses


@dataclasses.dataclass(frozen=True, slots=True)
class Parametro:
    valor: int
    secao: str  # onde o documento fecha o valor
    descricao: str


REGISTRO = {
    "ANTECEDENCIA_MINIMA_MINUTOS": Parametro(
        30, "docs/arch/modelagem-dados.md §3.5.7", "Antecedência mínima sem taxi dog, contra agora()"
    ),
    "ANTECEDENCIA_MAXIMA_DIAS": Parametro(
        30, "docs/arch/modelagem-dados.md §3.5.7 · docs/arch/concorrencia-agenda.md §10.9 D", "'1 mês' à frente — o horizonte de agendamento"
    ),
    "HORIZONTE_MINIMO_DIAS": Parametro(
        28,
        "docs/arch/modelagem-dados.md §3.5.5.5 · architecture.md §4.23.1 caso 4 · T-018",
        "Alerta de horizonte curto: buraco do roteiro do móvel até hoje + isto dispara o alerta da plataforma — "
        "o gerador diário vai até ANTECEDENCIA_MAXIMA_DIAS, e a diferença é a folga de dois dias",
    ),
    "INTERVALO_MAXIMO_ENTRE_PETS_MINUTOS": Parametro(
        0,
        "multiplos-pets.md §3.3",
        "Buraco máximo entre atendimentos da MESMA reserva — 0 = encostados ou simultâneos",
    ),
    "OBSERVACAO_MAX_CARACTERES": Parametro(
        500,
        "catalogo-servicos.md §6.2 · architecture.md §4.19",
        "Tamanho máximo da observação do atendimento, por pet, contado depois do strip — regra de entrada, sem CHECK",
    ),
    "CANCELAMENTO_SEM_CUSTO_HORAS": Parametro(
        4,
        "cancelamentos.md §3 · docs/arch/telas.md §17.11.16",
        "Até quantas horas antes do horário combinado o tutor cancela sem custo — medido contra o combinado (§4.17)",
    ),
    # ─── A remarcação tardia do MVP (T-027) — cancelamentos.md §2.4 ───
    # "Tardia" usa o mesmo CANCELAMENTO_SEM_CUSTO_HORAS: para o fornecedor,
    # cancelar e remarcar em cima da hora perdem o slot igual (§2.4).
    "REMARCACOES_TARDIAS_POR_RESERVA": Parametro(
        2,
        "cancelamentos.md §2.4 · docs/arch/modelagem-dados.md §3.7.6",
        "Quantas remarcações em cima da hora (origem CLIENTE) uma reserva permite — o limite que substitui a multa no MVP",
    ),
    "REMARCACAO_HORIZONTE_DIAS": Parametro(
        30,
        "cancelamentos.md §2.4 · docs/produto.md (remarcação tardia)",
        "Até quantos dias depois da data ORIGINAL da reserva a remarcação em cima da hora pode levar o horário",
    ),
    # ─── A montagem das viagens do taxi dog (T-030) ───
    "TOLERANCIA_ESPERA_MINUTOS": Parametro(
        15,
        "notificacoes.md §8 (N2) · docs/arch/telas.md §17.11.13 · T-031",
        "Quanto o motorista do taxi dog (e a van) espera depois de 'Cheguei' — passado isso, segue a rota "
        "(taxi-dog.html X5)",
    ),
    "BUSCA_NAO_REALIZADA_PRAZO_MINUTOS": Parametro(
        15,
        "cancelamentos.md §4.4 (G63) · notificacoes.md §5.12 · T-032",
        "Quanto tempo o tutor tem para responder à 'Busca não realizada', a partir do aviso — "
        "congelado na busca (prazo_resposta)",
    ),
    "TAXI_DOG_FOLGA_VOLTA_MINUTOS": Parametro(
        0,
        "notificacoes.md §5.5 · docs/arch/modelagem-dados.md §3.5.4 (fechado em 11/12/2026)",
        "A 'folga' da previsão de retorno sem volta montada: fim do atendimento + isto + deslocamento — "
        "o tempo entre o pet ficar pronto e o carro sair; 0 no ponto de partida, muda com dado do piloto",
    ),
    "FAIXA_HORARIO_MINUTOS": Parametro(
        10,
        "architecture.md §4.18",
        "Largura da faixa de horário mostrada ao cliente — nunca o minuto cravado",
    ),
    "PIX_PRAZO_MINUTOS": Parametro(
        20,
        "docs/arch/modelagem-dados.md §3.7.3 · docs/telas.md, pergunta 12",
        "Prazo do Pix do MVP, contado da criação da reserva — o mesmo do gateway no step 2",
    ),
    "PIX_SELO_EXPIRANDO_MINUTOS": Parametro(
        5,
        "docs/arch/telas.md §17.11.18",
        "No Painel da equipe, o Pix aguardando ganha o selo amarelo quando falta isto ou menos para expirar",
    ),
    # ─── Motor de notificações (T-022) — docs/notificacoes.md §2 e §3 ───
    "JANELA_SILENCIO_INICIO_HORA": Parametro(
        7,
        "notificacoes.md §3",
        "Hora de parede em que a janela de envio abre — o que cai antes desliza para cá",
    ),
    "JANELA_SILENCIO_FIM_HORA": Parametro(
        21,
        "notificacoes.md §3",
        "Hora de parede em que a janela fecha (exclusiva) — o que cai a partir dela desliza para a abertura do dia seguinte",
    ),
    "REGUA_M2_HORAS_ANTES": Parametro(
        24,
        "notificacoes.md §2",
        "M2, a confirmação: tantas horas antes do horário combinado",
    ),
    "REGUA_M3_HORA": Parametro(
        7,
        "notificacoes.md §2",
        "M3, o lembrete da 'manhã do dia': a hora de parede do dia do atendimento",
    ),
    "REGUA_M3_TARDE_A_PARTIR_HORA": Parametro(
        12,
        "notificacoes.md §2",
        "M3 sai mesmo com a M2 confirmada quando o atendimento começa DEPOIS desta hora de parede ('após 12h')",
    ),
    "REGUA_M4_HORAS_ANTES": Parametro(
        4, "notificacoes.md §2", "M4: tantas horas antes do horário combinado"
    ),
    "REGUA_PROXIMIDADE_MINUTOS": Parametro(
        120,
        "notificacoes.md §2.2",
        "Supressão por proximidade: a mensagem não existe se a reserva foi criada há menos disto do momento dela "
        "(dá os '> 26h' da M2 e os '> 6h' da M4)",
    ),
    "NOTIFICACAO_ATRASO_MAXIMO_MINUTOS": Parametro(
        30,
        "docs/arch/motor-notificacoes.md §15.2 · architecture.md §4.23",
        "Varredura que chega mais tarde que isto depois do momento devido não envia: registra SUPRIMIDA "
        "(PASSOU_DO_MOMENTO) — o texto ('amanhã', 'faltam 4h') já não vale",
    ),
    "VIACEP_CONSULTAS_POR_TUTOR_POR_HORA": Parametro(
        20,
        "docs/architecture.md §7, G106 (2) · T-062",
        "Teto de consultas ao ViaCEP de um tutor na última hora — passar dele não bloqueia: segue como ViaCEP fora do ar",
    ),
    "VIACEP_CONSULTAS_POR_HORA": Parametro(
        300,
        "docs/architecture.md §7, G106 (2) · T-062",
        "Teto GLOBAL de consultas ao ViaCEP na última hora, das três portas (tutor, fornecedor, busca anônima) — "
        "protege o IP do servidor do bloqueio do ViaCEP",
    ),
    "TOLERANCIA_NAO_COMPARECIMENTO_MINUTOS": Parametro(
        15,
        "cancelamentos.md §4.1 · docs/arch/telas.md §17.11.12 · T-025",
        "Prazo do cliente depois do FIM do bloco combinado: antes disso 'Não compareceu' não existe no painel — "
        "medido contra o combinado, nunca contra o previsto (§4.17)",
    ),
    "REGISTRO_TECNICO_MAX_CARACTERES": Parametro(
        500,
        "catalogo-servicos.md §6.3 · T-025",
        "Tamanho máximo do 'O que foi feito' da conclusão, contado depois do strip — o mesmo teto da observação do tutor",
    ),
    # ─── O deslize da fila do móvel (T-026) — notificacoes.md §6.3 ───
    "DESLIZE_PRIMEIRO_AVISO_MINUTOS": Parametro(
        20,
        "notificacoes.md §6.3 (N5)",
        "Deslize do previsto sobre o combinado a partir do qual o tutor é avisado — abaixo disso é o colchão da grade",
    ),
    "DESLIZE_NOVO_AVISO_MINUTOS": Parametro(
        30,
        "notificacoes.md §6.3 (N5)",
        "Depois do primeiro aviso, um novo a cada tantos minutos a mais de deslize (20 → 50 → 80)",
    ),
    "ATRASO_CONSULTA_MINUTOS": Parametro(
        90,
        "notificacoes.md §6.3 · cancelamentos.md §7.1, §7.5 · T-089",
        "Deslize em que o aviso vira a consulta com direito de recusa — o deslize da fila para de avisar aqui. "
        "A consulta mede contra o COMBINADO: combinado + isto, ainda AGENDADO, e o tutor é consultado (§7.2)",
    ),
    "ATRASO_AVISO_PAINEL_MINUTOS": Parametro(
        60,
        "cancelamentos.md §7.6 (C8) · T-089",
        "Combinado + isto, ainda AGENDADO: o cartão fica 'Atrasado' e o painel avisa — só no painel, nunca "
        "WhatsApp —, antes de a plataforma consultar o tutor em ATRASO_CONSULTA_MINUTOS",
    ),
    # ─── Avaliação e contestação (T-034) — cancelamentos.md §6.3, §8.1 ───
    "AVALIACAO_AMOSTRA_MINIMA": Parametro(
        10,
        "cancelamentos.md §8.1 (C10) · docs/arch/telas.md §17.11.7",
        "Avaliações mínimas para a nota do pet shop aparecer — abaixo disso, 'sem avaliações ainda'",
    ),
    "AVALIACAO_COMENTARIO_MAX_CARACTERES": Parametro(
        500,
        "docs/arch/telas.md §17.11.16 · T-034",
        "Tamanho máximo do comentário da avaliação, contado depois do strip — o mesmo teto da observação do tutor",
    ),
    "CONTESTACAO_HORAS": Parametro(
        24,
        "cancelamentos.md §6.3 · docs/arch/telas.md §17.11.16",
        "Janela para o tutor contestar o não comparecimento, em horas CORRIDAS contadas da declaração — "
        "fim de semana conta, porque há pet shop que abre sábado e domingo (decisão da Thábata, 12/12/2026)",
    ),
    "CONTESTACAO_TEXTO_MAX_CARACTERES": Parametro(
        1000,
        "docs/arch/telas.md §17.11.16 · T-034",
        "Tamanho máximo do 'Conte o que houve' da contestação, contado depois do strip",
    ),
    "RETENCAO_CANCELAMENTO_TARDIO_PERCENTUAL": Parametro(
        25,
        "cancelamentos.md §3 · docs/arch/modelagem-dados.md §3.7.4 · T-033",
        "Quanto do valor do pet fica com o pet shop quando o tutor cancela com menos de CANCELAMENTO_SEM_CUSTO_HORAS",
    ),
    "RETENCAO_NAO_COMPARECEU_PERCENTUAL": Parametro(
        50,
        "cancelamentos.md §3 · notificacoes.md §10",
        "Quanto do valor do pet fica com o pet shop no não comparecimento declarado",
    ),
    "NAO_COMPARECEU_DEPOIS_DO_DIA_DIAS": Parametro(
        7,
        "cancelamentos.md §4.2 · G142",
        "Quantos dias depois do dia do atendimento o dono ainda declara o não comparecimento esquecido",
    ),
    # ─── Fechar o dia e confiabilidade (T-035) — cancelamentos.md §5.3, §8 ───
    "FECHAR_DIA_REMARCAR_HORAS": Parametro(
        24,
        "cancelamentos.md §5.3 · T-035",
        "Horas, contadas do fechamento, em que quem já pagou escolhe outro horário levando o Pix — congelado "
        "no fechamento (decisão da Thábata, 13/12/2026)",
    ),
    "FECHAR_DIA_DEVOLUCAO_HORAS": Parametro(
        24,
        "cancelamentos.md topo, §5.3 · docs/telas.md pendência 5",
        "Prazo do pet shop para devolver o Pix pelo Pix, contado da recusa do tutor ou do fim do prazo de remarcar",
    ),
    # ─── Devolver pelo Pix (T-073) — docs/arch/telas.md §17.11.19 item 23a, G143 ───
    "DEVOLUCAO_PIX_HORAS": Parametro(
        24,
        "cancelamentos.md topo, §4.3 · docs/arch/telas.md §17.11.19 item 23a · architecture.md G143",
        "Prazo do pet shop para devolver o Pix pelo Pix, contado do cancelamento, da declaração do não "
        "comparecimento ou da decisão do admin na contestação aceita (o do 'Fechar o dia' é "
        "FECHAR_DIA_DEVOLUCAO_HORAS, congelado no fechamento)",
    ),
    "CONFIABILIDADE_ATRASO_MINUTOS": Parametro(
        20,
        "docs/arch/telas.md §17.11.17 · cancelamentos.md §8 · T-035",
        "A partir de quantos minutos depois do combinado o atendimento conta como 'atraso' em Minha confiabilidade",
    ),
    # ─── Limite de tentativas (T-041) — docs/arch/seguranca-lgpd.md §16.6, G52 ───
    # Janela FIXA: o contador zera no começo de cada janela (`contas.limites`). Todo POST
    # conta, certo ou errado — o limite é de tentativas, não de erros.
    "LIMITE_ENTRAR_JANELA_MINUTOS": Parametro(
        15, "docs/arch/seguranca-lgpd.md §16.6 · T-041", "Janela do limite do 'Entrar' (o do site e o /admin/login/)"
    ),
    "LIMITE_ENTRAR_POR_IP": Parametro(
        20, "docs/arch/seguranca-lgpd.md §16.6 · T-041", "Tentativas de entrar de um mesmo IP na janela"
    ),
    "LIMITE_ENTRAR_POR_IDENTIFICADOR": Parametro(
        10,
        "docs/arch/seguranca-lgpd.md §16.6 · T-041",
        "Tentativas de entrar no mesmo celular, e-mail ou usuário na janela, de qualquer IP",
    ),
    "LIMITE_CRIAR_CONTA_JANELA_MINUTOS": Parametro(
        60, "docs/arch/seguranca-lgpd.md §16.6 · T-041", "Janela do limite do 'Criar conta'"
    ),
    "LIMITE_CRIAR_CONTA_POR_IP": Parametro(
        10,
        "docs/arch/seguranca-lgpd.md §16.6 · T-041",
        "POSTs do 'Criar conta' de um mesmo IP na janela — o 'Este celular já tem conta' revela quem é tutor",
    ),
    "LIMITE_LINK_SENHA_JANELA_MINUTOS": Parametro(
        60, "docs/arch/seguranca-lgpd.md §16.6 · T-041", "Janela do limite do 'Esqueci a senha' (e do 'Mandar de novo')"
    ),
    "LIMITE_LINK_SENHA_POR_IP": Parametro(
        10, "docs/arch/seguranca-lgpd.md §16.6 · T-041", "Pedidos do link de senha nova de um mesmo IP na janela"
    ),
    "LIMITE_LINK_SENHA_POR_EMAIL": Parametro(
        3,
        "docs/arch/seguranca-lgpd.md §16.6 · T-041",
        "Pedidos do link para o mesmo e-mail na janela, de qualquer IP — o 'Mandar de novo' não enche a caixa de alguém",
    ),
    "LIMITE_MINHA_CONTA_JANELA_MINUTOS": Parametro(
        60, "docs/arch/seguranca-lgpd.md §16.6 · T-041", "Janela do limite de Minha conta (celular, e-mail e senha) e da senha que a equipe confirma"
    ),
    "LIMITE_MINHA_CONTA_POR_USUARIO": Parametro(
        10,
        "docs/arch/seguranca-lgpd.md §16.6 · T-041",
        "POSTs de um mesmo login, somados, em /conta/celular/, /conta/email/, /conta/senha/ e na senha que a equipe confirma, na janela",
    ),
    "SENHA_DA_EQUIPE_VALE_MINUTOS": Parametro(
        15,
        "docs/arch/seguranca-lgpd.md §16.6 · G158",
        "Minutos sem usar o Admin nem as ações do back-office até a equipe digitar a senha de novo",
    ),
    "LIMITE_BUSCA_CEP_JANELA_MINUTOS": Parametro(
        15, "docs/arch/seguranca-lgpd.md §16.6 · G52 · T-041", "Janela do limite da busca por CEP"
    ),
    "LIMITE_BUSCA_CEP_POR_IP": Parametro(
        30,
        "docs/arch/seguranca-lgpd.md §16.6 · G52 · T-041",
        "Buscas por CEP de um mesmo IP na janela — os botões das cidades não contam",
    ),
}


class ParametroDesconhecido(LookupError):
    """Nome fora do registro é bug de quem chama — falha barulhenta (§4.23),
    nunca um default silencioso."""


def parametro(nome):
    try:
        return REGISTRO[nome].valor
    except KeyError:
        raise ParametroDesconhecido(f"'{nome}' não está registrado em nucleo/parametros.py.") from None
