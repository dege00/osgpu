import getpass
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.senhas import erros_de_senha
from core.tema_senha import gerar_hash


def _ler(pergunta):
    """getpass esconde a digitação; se não houver terminal (EOF), cai para input()."""
    try:
        return getpass.getpass(pergunta)
    except EOFError:
        return input(pergunta)


class Command(BaseCommand):
    help = "Gera a linha PAINEL_TEMA_SENHA_HASH para o .env (senha do painel secreto de personalização)."

    def add_arguments(self, parser):
        parser.add_argument("--gravar-env", action="store_true", help="Grava a linha em backend/.env.local (só desenvolvimento).")

    def handle(self, *args, **options):
        senha = (_ler("Senha do painel de tema: ") or "").strip()
        if not senha:
            raise CommandError("Informe uma senha.")
        if (_ler("Repita a senha: ") or "").strip() != senha:
            raise CommandError("As senhas não conferem.")
        erros = erros_de_senha(senha)
        if erros:
            raise CommandError("Senha fraca: " + "; ".join(erros))
        if len(senha) < 12:
            self.stderr.write(self.style.WARNING("Aviso: senha curta. Na VPS use 12 caracteres ou mais."))

        linha = f"PAINEL_TEMA_SENHA_HASH={gerar_hash(senha)}"
        self.stdout.write(linha)
        if options.get("gravar_env"):
            caminho = Path(settings.BASE_DIR) / ".env.local"
            linhas = caminho.read_text(encoding="utf-8").splitlines() if caminho.exists() else []
            novas, achou = [], False
            for atual in linhas:
                if atual.startswith("PAINEL_TEMA_SENHA_HASH="):
                    novas.append(linha)
                    achou = True
                else:
                    novas.append(atual)
            if not achou:
                novas.append(linha)
            caminho.write_text("\n".join(novas) + "\n", encoding="utf-8")
            self.stdout.write(self.style.SUCCESS(f"Linha gravada em {caminho}. Reinicie o servidor para ele ler o arquivo."))
        else:
            self.stdout.write("\nCole a linha acima no .env da raiz (sem aspas) e rode: docker compose up -d --force-recreate backend")
