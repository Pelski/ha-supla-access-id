# SUPLA Access ID

Dodaj do Home Assistanta urządzenia udostępnione Ci w SUPLI. Wystarczą **adres serwera, identyfikator dostępu i jego hasło** — nie potrzebujesz konta właściciela, tokenu REST ani MQTT. Integracja odbiera stan bezpośrednio z serwera SUPLA przez TLS.

[Instalacja](#instalacja) · [Konfiguracja](#konfiguracja) · [Obsługiwane kanały](#obsługiwane-kanały) · [Rozwiązywanie problemów](#rozwiązywanie-problemów)

## Instalacja

### Home Assistant 2026.11 i nowszy — Marketplace

**Marketplace** jest wbudowany w Home Assistanta i zastępuje HACS. Nie instaluj osobno HACS.

1. Jako administrator otwórz **Ustawienia → Marketplace** i zaakceptuj ostrzeżenie o dodatkach społeczności.
2. W prawym górnym rogu wybierz **Dodaj z linku** (*Add from link*). Wklej adres tego repozytorium po opublikowaniu go jako **publiczne repozytorium na GitHubie**. Jeśli HA poprosi, połącz konto GitHub.
3. Wybierz **Dodaj**. Jeżeli Marketplace poprosi o typ, wybierz **Integracja** (*Integration*).
4. Otwórz **SUPLA Access ID** na liście i wybierz **Zainstaluj**. Uruchom ponownie HA, jeśli zostaniesz o to poproszony.

[Dokumentacja Marketplace](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)

### Home Assistant 2026.2–2026.10 — HACS

W zainstalowanym HACS wybierz **⋮ → Własne repozytoria** (*Custom repositories*), podaj adres publicznego repozytorium na GitHubie i wybierz typ **Integracja**. Pobierz **SUPLA Access ID** i zrestartuj Home Assistanta. Zobacz [instrukcję HACS](https://www.hacs.xyz/docs/faq/custom_repositories/).

### Instalacja ręczna

Jeśli repozytorium jest prywatne lub nie zostało jeszcze opublikowane, skopiuj katalog [`custom_components/supla_access_id`](custom_components/supla_access_id) do katalogu konfiguracji HA tak, aby powstał `/config/custom_components/supla_access_id/manifest.json`. Zrestartuj Home Assistanta.

## Konfiguracja

1. W HA przejdź do **Ustawienia → Urządzenia i usługi → Dodaj integrację → SUPLA Access ID**. Podaj nazwę hosta bez `https://`, identyfikator i hasło. Domyślny port TLS to `2016`.
2. Poproś właściciela o chwilowe włączenie w SUPLA Cloud **rejestracji nowych klientów / aplikacji**, nie urządzeń I/O. Możesz dodać integrację wcześniej — będzie ponawiać połączenie z tym samym GUID-em. Klient pojawi się w SUPLA jako `Home Assistant (Access ID)`.
3. Przy wpisie **SUPLA Access ID** wybierz **Konfiguruj** i zaznacz kanały do udostępnienia w HA. Przed wyborem integracja nie udostępnia sterowania. Po rejestracji właściciel może zamknąć okno rejestracji.

### Wiele dostępów i kopie zapasowe

Każdy wpis ma własny GUID i wybór kanałów. Możesz dodać wiele Access ID na jednym serwerze, ale nie ten sam identyfikator na tym samym hoście i porcie. Jeśli dwa dostępy widzą tę samą bramę, wybierz ją tylko w jednym wpisie.

Restart z zachowanym katalogiem `/config` nie wymaga ponownego parowania. Zmiana hasła przez **Ponownie skonfiguruj** zachowuje GUID; usunięcie wpisu i dodanie go od nowa tworzy nowego klienta. Zrób kopię konfiguracji, ale nie publikuj plików `.storage` ani hasła. Nie uruchamiaj dwóch instancji HA z kopią tego samego wpisu jednocześnie.

## Obsługiwane kanały

| Kanały SUPLA | Encja HA | Zachowanie |
| --- | --- | --- |
| Bramy i bramy garażowe | `cover` | Osobne OPEN i CLOSE. Stan z głównego kontaktronu; nie informuje, czy brama jest *całkowicie* otwarta. Bez wiarygodnego stanu brak sterowania; integracja nie wysyła impulsu toggle. |
| Rolety i okna dachowe | `cover` | Otwórz, zamknij, zatrzymaj i ustaw pozycję; pozycja z urządzenia. |
| Włączniki światła | `light` | Włącz/wyłącz. |
| Gniazdka, przekaźniki i automaty schodowe | `switch` | Włącz/wyłącz. |
| Kontaktrony drzwi, okien i bram | `binary_sensor` | Stan styku. |
| Termometry i higrometry | `sensor` | Temperatura i wilgotność; urządzenie kombinowane daje dwie encje. |

Nieznane funkcje są pomijane. Integracja nie udostępnia scen, grup, zamków, HVAC, liczników ani regulacji RGB/ściemniania. Wybór encji w HA nie nadaje dodatkowych uprawnień w SUPLA. Dla bramy, gdy główny i częściowy kontaktron są powiązane jednocześnie, główny musi być widoczny jako kanał dla Access ID, żeby dało się rozróżnić ich dostępność. Nie musisz dodawać go jako osobnej encji w HA.

## Rozwiązywanie problemów

| Objaw | Co sprawdzić |
| --- | --- |
| SUPLA odmawia rejestracji (`17`) | Czy właściciel włączył rejestrację nowych **klientów** i czy okno jeszcze trwa. |
| Brak kanałów na liście | Czy klient się zarejestrował i czy do Access ID przypisano właściwą lokalizację. Sprawdź dziennik HA: `custom_components.supla_access_id.client`. |
| Brama ma nieznany stan i nie reaguje | Sprawdź główny kontaktron. Bez wiarygodnego stanu integracja nie wysyła poleceń ruchu. |

## Test lokalny

```sh
uv run --python 3.13 --with pytest-homeassistant-custom-component==0.13.315 \
  python -m pytest -q tests/test_integration.py
```

Testy używają lokalnego serwera TLS i nie połączą się z prawdziwym urządzeniem. Format pakietów: [SUPLA SRPC, `proto.h`](https://github.com/SUPLA/supla-core/blob/18abf34ca321b3bdad247dc5a92500791fc07ef5/supla-common/proto.h).
