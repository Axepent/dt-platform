#!/bin/sh
# Запуск з кореня репозиторію: sh security/pki.sh
set -eu
export MSYS_NO_PATHCONV=1
umask 077

if [ ! -f platform/docker-compose.yml ]; then
    echo 'Запустіть сценарій з кореня dt-platform.' >&2
    exit 1
fi

if [ -d platform/certs ]; then
    echo 'Каталог platform/certs уже існує. Наявні сертифікати збережено.' >&2
    exit 1
fi

# До завершення випуску Compose не бачить неповного комплекту.
stage=$(mktemp -d platform/.pki.XXXXXX)
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 1' HUP INT TERM

(
    cd "$stage"

    key() {
        openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$1.key"
    }

    issue() {
        key "$1"
        openssl req -new -key "$1.key" -subj "/O=PZKS lab/CN=$2" -out "$1.csr"
        printf '%s\n' "$3" > ext.cnf
        openssl x509 -req -in "$1.csr" -CA ca.crt -CAkey ca.key \
            -CAcreateserial -sha256 -days 365 -extfile ext.cnf -out "$1.crt"
    }

    key ca
    openssl req -x509 -new -key ca.key -sha256 -days 365 \
        -subj "/O=PZKS lab/CN=dt-lab-ca" -out ca.crt \
        -addext 'basicConstraints=critical,CA:TRUE' \
        -addext 'keyUsage=critical,keyCertSign,cRLSign'

    issue server mosquitto 'subjectAltName=DNS:mosquitto,DNS:localhost
extendedKeyUsage=serverAuth'
    for name in mannequin-01 mannequin-02 verifier ditto; do
        issue "$name" "$name" 'extendedKeyUsage=clientAuth'
    done

    rm -f ./*.csr ext.cnf
    # Контейнер монтує лише три файли. Mosquitto читає ключ як непривілейований користувач.
    # Каталог на хості має режим 0700 і обмежує доступ до ключів.
    chmod 644 ca.crt server.crt server.key
)

# Git Bash та GNU mv: -T запобігає перенесенню в наявний каталог.
mv -T -- "$stage" platform/certs
echo 'Сертифікати створено в platform/certs.'
