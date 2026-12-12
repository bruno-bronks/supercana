"""Configuração comum dos testes.

Perfil Hypothesis "fast" (menos exemplos) só quando HYPOTHESIS_PROFILE=fast, usado nas
rodadas de mutação, que executam a suíte uma vez por mutante. Os gates usam o padrão.
"""

import os

from hypothesis import settings

settings.register_profile("fast", max_examples=10, deadline=None)
if os.environ.get("HYPOTHESIS_PROFILE") == "fast":
    settings.load_profile("fast")
