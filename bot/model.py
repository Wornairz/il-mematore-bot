"""The language model, of any provider: what is chosen in the settings, nothing built in."""
import inspect

from pydantic_ai.exceptions import UserError
from pydantic_ai.models import infer_model
from pydantic_ai.providers import infer_provider, infer_provider_class


def build_model(name, api_key="", base_url=""):
    """The model called "provider:model", with the key and the address of the settings. Raises ValueError."""
    options = {k: v for k, v in {"api_key": api_key, "base_url": base_url}.items() if v}

    def provider(provider_name):
        if not options:
            return infer_provider(provider_name)
        cls = infer_provider_class(provider_name)
        for option in options:
            if option not in inspect.signature(cls).parameters:
                raise UserError(f"the provider does not take MEMATORE_{option.upper()}")
        return cls(**options)

    try:
        return infer_model(name, provider_factory=provider)
    except (UserError, ValueError, ImportError) as e:
        # The library's own messages name the variables of each provider: here there is one name for all of them.
        hint = str(e)
        if not api_key and isinstance(e, UserError):
            hint = "check MEMATORE_API_KEY (and MEMATORE_BASE_URL, for a server of your own)"
        raise ValueError(f"Cannot use the model '{name}': {hint}") from e
