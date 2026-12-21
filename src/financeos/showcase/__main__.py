import sys

from financeos.provenance import require_checkout

require_checkout("python -m financeos.showcase")

from financeos.showcase.export import main  # noqa: E402

sys.exit(main())
