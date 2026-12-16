"""Catálogo das funções que um usuário (não administrador) pode receber.

Cada função é uma ação do negócio, conferida pelo backend em cada endpoint
(veja PorFuncao em views.py). O frontend usa a mesma lista só para esconder
menus e botões. O administrador da loja tem todas as funções automaticamente.

Para criar uma função nova: adicione aqui, proteja o endpoint com ela e, se
fizer sentido, inclua nos MODELOS. Nunca renomeie uma chave existente sem uma
migration que converta o valor gravado nos usuários.
"""

GRUPOS = [
    ("Ordens de serviço", [
        ("os.ver_todas", "Ver as OS de todos os técnicos (sem isto, vê só as dele e as sem técnico)"),
        ("os.criar", "Abrir OS"),
        ("os.editar", "Editar OS: laudo, itens, fotos, assinatura e status"),
        ("os.excluir", "Excluir OS"),
        ("os.receber", "Registrar pagamento de OS"),
    ]),
    ("Clientes", [
        ("clientes.editar", "Cadastrar, editar e excluir clientes"),
    ]),
    ("Estoque e serviços", [
        ("estoque.editar", "Cadastrar e alterar peças"),
        ("servicos.editar", "Cadastrar e alterar serviços"),
        ("custos.ver", "Ver custo das peças e lucro das OS"),
    ]),
    ("Financeiro", [
        ("financeiro.ver", "Ver o financeiro e os valores do painel inicial"),
        ("financeiro.lancar", "Lançar e excluir entradas e saídas"),
    ]),
    ("Loja", [
        ("loja.configurar", "Alterar dados da loja, logotipo e checklist de entrada"),
        ("dados.exportar", "Exportar clientes e peças (Excel)"),
        ("vitrine.editar", "Ver e editar a vitrine (catálogo público)"),
    ]),
]

FUNCOES = {chave: rotulo for _, itens in GRUPOS for chave, rotulo in itens}
TODAS = list(FUNCOES)

# Conjuntos prontos que a tela de usuários oferece para marcar as caixinhas de uma vez.
MODELOS = {
    "tecnico": ["os.criar", "os.editar"],
    "atendente": ["os.ver_todas", "os.criar", "os.editar", "os.receber", "clientes.editar"],
}


def validar_funcoes(valor):
    """Devolve a lista limpa (sem repetição, na ordem do catálogo) ou levanta ValueError."""
    if not isinstance(valor, list) or any(not isinstance(f, str) for f in valor):
        raise ValueError("Envie uma lista de funções.")
    desconhecidas = sorted(set(valor) - set(FUNCOES))
    if desconhecidas:
        raise ValueError("Função desconhecida: " + ", ".join(desconhecidas))
    return [f for f in TODAS if f in set(valor)]
