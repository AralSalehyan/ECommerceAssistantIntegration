class ImproperlyConfigured(Exception):
    """Raised when runtime configuration is invalid."""


class CapabilityNotSupported(Exception):
    """Raised when an adapter capability is called but unsupported."""


class ShopifyGraphQLError(Exception):
    """Raised for Shopify GraphQL top-level errors."""
