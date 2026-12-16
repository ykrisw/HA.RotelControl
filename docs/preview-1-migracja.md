# Instalacja próbna HA.RotelControl 1.0.0 Preview 1 i powrót do `rotel`

Procedura dotyczy Home Assistant Core 2026.12.2 oraz testów RC‑1572MKII.
Wariant próbny przenosi ustawienia ręcznie przez kreator i zachowuje poprzednią
integrację jako drogę powrotu. Domeny `rotel` i `rotel_control` mają osobne wpisy,
urządzenia i encje. Home Assistant przydzieli nowej encji wolny identyfikator.
Dotychczasowe karty, sceny, skrypty i automatyzacje zachowają swoje odwołania.
Starsze usługi `rotel`, np. regulacja barwy i funkcje serwisowe, pozostają
częścią starej integracji.

## 1. Przygotowanie

1. Ustal, czy obecny `rotel` jest wpisem w **Ustawienia → Urządzenia oraz usługi**,
   czy platformą `rotel` zadeklarowaną pod `media_player` w YAML, w tym w pliku
   dołączanym przez `!include`. Ustal też wersję Core. Przy innej wersji odłóż
   ten test albo użyj odizolowanej instancji o wersji docelowej.
2. Utwórz pełną kopię zapasową HA, pobierz ją i sprawdź, czy masz dane potrzebne
   do przywrócenia zaszyfrowanej kopii. Zachowaj też kopię aktualnego pliku YAML
   lub jego fragmentu, jeśli stara integracja go używa.
3. Zapisz prywatnie IP i port TCP ROTEL-a, limit głośności, identyfikator starej
   encji i bieżący stan powiązanych automatyzacji. Uwzględnij sceny, skrypty
   oraz piloty z bezpośrednim odwołaniem do encji lub usług `rotel`. Pozostaw
   istniejący panel i jego zasoby na miejscu.
4. Wybierz okno testowe. Wstrzymaj automatyzacje, które mogą wydawać polecenia
   ROTEL-owi. Przed sprawdzaniem zasilania i głośności ustaw urządzenie fizycznie
   na bezpiecznym poziomie. ROTEL może zapamiętywać poziom po wyłączeniu.
   Limit HA dotyczy poleceń integracji, a pokrętło i pamięć urządzenia mają
   własne działanie.

## 2. Instalacja przed publikacją

Marketplace w docelowej wersji HA pobiera gałąź domyślną, kiedy repozytorium
nie ma wydania. Domyślny `main` projektu nie zawiera jeszcze Preview 1.
Do kontrolowanego testu użyj archiwum źródła **z konkretnego commitu
zweryfikowanego w raporcie**, dostępnego do pobrania na GitHubie. Rozpakuj je
lokalnie i przenieś tylko cały katalog `custom_components/rotel_control`
do katalogu `custom_components` w konfiguracji HA. Wykorzystaj istniejący,
zaufany dostęp do plików HA, np. udział sieciowy lub menedżer plików.
Zachowaj pliki `LICENSE` i `NOTICE` w kopiowanym katalogu. Katalog
`custom_components/rotel` pozostaw na miejscu. Jeśli istnieje już
`custom_components/rotel_control`, najpierw ustal pochodzenie tej instalacji
i zabezpiecz jej pliki. Przy instalacji zarządzanej przez Marketplace użyj
jego mechanizmu odinstalowania lub aktualizacji zamiast nadpisywania plików.

Po opublikowaniu wersji można użyć Marketplace i włączyć wersje
przedpremierowe. Przejście z ręcznej kopii na Marketplace wykonaj po teście.
Sprawdź wtedy, czy Marketplace rozpoznaje tę kopię, zanim zezwolisz mu
zastąpić katalog. Wpis `rotel_control` i jego kopię zapasową zachowaj.

## 3. Przełączenie na Preview 1

1. **Zatrzymaj starą integrację przed otwarciem kreatora Preview 1.** Jeśli
   istnieje wpis konfiguracyjny, wyłącz go w UI. Jeśli używasz YAML, wyłącz
   wyłącznie blok z `platform: rotel`, zachowując resztę sekcji `media_player`.
   Sprawdź konfigurację HA. Zachowaj pliki i wpis starej integracji.
2. Po skopiowaniu pakietu i wyłączeniu starego rozwiązania uruchom ponownie
   Core i odśwież kartę Home Assistant w przeglądarce. Potwierdź, że stary pilot i stara encja nie sterują urządzeniem.
   Odpytanie ROTEL-a następuje już przy zatwierdzaniu kreatora, dlatego
   uruchamianie obu integracji na tym samym porcie nie należy do procedury.
3. Dodaj **HA.RotelControl** przez **Urządzenia oraz usługi → Dodaj integrację**.
   Podaj IP i port urządzenia. Zacznij od konserwatywnego limitu dobranego
   do sprzętu. Zachowaj automatyczne tworzenie nowego panelu. Do pierwszych
   prób używaj nowego panelu, a stare automatyzacje pozostaw wstrzymane.
4. Potwierdź zgodność odczytu z wyświetlaczem ROTEL-a, także dla głośności
   `0`. Przy bezpiecznym poziomie sprawdź pojedynczy krok plus/minus,
   zatrzymanie po puszczeniu przycisku, limit, wyciszenie, źródła i Stand-by.
   Dopiero po tych próbach sprawdź krótką utratę łączności przy niskiej
   głośności. Oczekuj niedostępności w HA, powrotu aktualnego stanu
   i braku samoczynnego ponowienia zleconej regulacji. Po restarcie Core
   encja i panel powinny zachować konfigurację. Przy rozbieżności poziomu,
   niezamówionej zmianie lub problemie z odzyskiwaniem zakończ próbę i wróć
   do poprzedniego rozwiązania.

## 4. Szybki powrót

1. Wstrzymaj automatyzacje, które podczas próby zostały przepięte na Preview 1,
   i przerwij operacje z nowego panelu. Wyłącz wpis `rotel_control` w HA.
   Sprawdź, czy jego encja i panel zostały wyładowane. Jeśli HA wymaga restartu
   do wyładowania, wykonaj go przed ponownym uruchomieniem starej integracji.
2. Włącz zachowany wpis `rotel` albo przywróć dokładnie poprzedni blok YAML.
   Po zmianie YAML sprawdź konfigurację i uruchom ponownie Core. Sprawdź
   działanie starej encji i starego panelu przy bezpiecznej głośności, następnie
   przywróć odwołania automatyzacji i ich zapisany stan.
3. Gdy powrót działa, możesz usunąć wyłączony wpis `rotel_control`. Usuń
   ręcznie zainstalowany katalog `custom_components/rotel_control` albo
   odinstaluj pakiet w Marketplace, jeśli to on go zainstalował. Pozostaw
   `custom_components/rotel` oraz stare zasoby. Pełną kopię HA przywróć
   tylko wtedy, gdy odtworzenie poprzedniego wpisu lub YAML nie wystarcza.
