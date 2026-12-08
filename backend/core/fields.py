from rest_framework import serializers


class RelativeImageField(serializers.ImageField):
    """Imagem sempre representada por caminho relativo (/media/...)."""

    def to_representation(self, value):
        if not value:
            return None
        try:
            return value.url
        except (AttributeError, ValueError):
            return None


def url_relativa_media(arquivo):
    """URL relativa (/media/...) de um arquivo, ou None se não houver/ não for do servidor."""
    if not arquivo:
        return None
    try:
        url = arquivo.url
    except (AttributeError, ValueError):
        return None
    return url if isinstance(url, str) and url.startswith("/media/") else None
