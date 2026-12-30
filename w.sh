#!/usr/bin/env bash
# w.sh — wdrozenie patcha jednym poleceniem: ./w.sh [nazwa.txt]
# Szuka patcha, robi pull, aplikuje, testuje, commituje i pyta o push.
set -u

die() {
  echo "STOP: $1"
  exit 1
}

cd "$(git rev-parse --show-toplevel 2>/dev/null)" || die "to nie jest repozytorium git."

# Pliki wygladajace na patche (zawieraja diff) w katalogu repo.
patch_files=()
for f in *.txt *.patch; do
  [ -f "$f" ] || continue
  if grep -q '^diff --git' "$f" 2>/dev/null; then
    patch_files+=("$f")
  fi
done

echo "[1/7] Sprawdzam drzewo robocze..."
dirty=""
while IFS= read -r line; do
  [ -n "$line" ] || continue
  path="${line:3}"
  skip=0
  for pf in ${patch_files[@]+"${patch_files[@]}"}; do
    if [ "$path" = "$pf" ]; then
      skip=1
      break
    fi
  done
  [ "$skip" -eq 1 ] || dirty="${dirty}${line}
"
done <<EOF
$(git status --porcelain)
EOF
if [ -n "$dirty" ]; then
  echo "Masz niezacommitowane zmiany, nie nadpisuje ich:"
  printf '%s' "$dirty"
  die "zacommituj albo cofnij zmiany i uruchom ./w.sh jeszcze raz."
fi

echo "[2/7] git pull..."
git pull --ff-only || die "git pull nie przeszedl. Nic nie zaaplikowalem."

# Wybor patcha: argument albo jedyny, ktory aplikuje sie czysto.
# Stare, juz wdrozone pliki patchy w repo sa pomijane (nie aplikuja sie).
patch=""
if [ $# -ge 1 ]; then
  patch="$1"
  [ -f "$patch" ] || die "nie ma pliku: $patch"
  grep -q '^diff --git' "$patch" 2>/dev/null || die "plik $patch nie wyglada na patch."
else
  candidates=()
  for f in *.txt *.patch; do
    [ -f "$f" ] || continue
    grep -q '^diff --git' "$f" 2>/dev/null || continue
    if git apply --check "$f" >/dev/null 2>&1; then
      candidates+=("$f")
    fi
  done
  if [ "${#candidates[@]}" -eq 0 ]; then
    die "brak patcha do wdrozenia. Wgraj plik patcha do katalogu repo."
  fi
  if [ "${#candidates[@]}" -gt 1 ]; then
    echo "Kilka patchy aplikuje sie czysto:"
    printf '  %s\n' "${candidates[@]}"
    die "wybierz jeden: ./w.sh nazwa.txt"
  fi
  patch="${candidates[0]}"
fi

echo "[3/7] Patch: $patch"
git apply --check "$patch" || die "patch sie nie aplikuje. Nic nie zmienilem."
git apply "$patch" || die "aplikacja patcha nie przeszla."

echo "[4/7] Testy JS..."
if ! node --test tests/catalog-ui.test.cjs tests/catalog-loader.test.cjs tests/service-worker.test.cjs quiz/quiz.test.mjs; then
  die "testy JS nie przeszly. Patch zostaje zaaplikowany do sprawdzenia, bez commita."
fi

echo "[5/7] Testy Python..."
if ! python3 -m unittest discover -s tests -p 'test_*.py'; then
  die "testy Python nie przeszly. Patch zostaje zaaplikowany do sprawdzenia, bez commita."
fi

echo "[6/7] Usuwam plik patcha i dodaje zmiany..."
rm "$patch" || die "nie moge usunac pliku patcha: $patch"
git add -A || die "git add nie przeszedl."
if git diff --cached --quiet; then
  die "brak zmian do commita."
fi
git status --short

printf 'Opis commita: '
if ! read -r opis; then
  die "brak opisu. Zmiany sa dodane (git add), bez commita."
fi
if [ -z "$opis" ]; then
  die "pusty opis. Zmiany sa dodane (git add), bez commita."
fi
git commit -m "$opis" || die "git commit nie przeszedl."

echo "[7/7] Commit gotowy."
printf 'Push? (t/n): '
if ! read -r odp; then
  echo "Bez pusha. Jak bedziesz gotowy: git push"
  exit 0
fi
case "$odp" in
  t|T)
    git push || die "git push nie przeszedl. Commit jest lokalnie."
    echo "Wypchniete. Gotowe!"
    ;;
  *)
    echo "Bez pusha. Jak bedziesz gotowy: git push"
    ;;
esac
