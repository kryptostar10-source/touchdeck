#!/bin/bash
# TouchDeck → Mac: wird vom Pi per SSH aufgerufen. In ~/.ssh/authorized_keys ist dieses Skript als
# fester Befehl eingetragen – der Schlüssel des Pi kann also NUR Kurzbefehle auflisten und starten.
cmd="${SSH_ORIGINAL_COMMAND:-}"
case "$cmd" in
    list)
        exec /usr/bin/shortcuts list ;;
    "run "*)
        name="${cmd#run }" ;;
    *)
        echo "Nicht erlaubt"; exit 2 ;;
esac
# nur Kurzbefehle, die es wirklich gibt (genauer Name, nichts anderes)
if ! /usr/bin/shortcuts list | grep -Fxq -- "$name"; then
    echo "Kurzbefehl „$name“ gibt es auf dem Mac nicht"
    exit 3
fi
exec /usr/bin/shortcuts run "$name"
