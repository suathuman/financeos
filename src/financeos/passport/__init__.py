"""AI Decision Passport (ADR-0100, products section 4): schema, validator, field-to-source map, synthetic
generator. See docs/02_ARCHITECTURE.md for the contract of this package."""
from financeos.passport.schema import PassportError, errors, load_schema, validate
from financeos.passport.synthetic import generate_synthetic

__all__ = ["PassportError", "errors", "generate_synthetic", "load_schema", "validate"]
