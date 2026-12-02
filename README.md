# SUPLA Access ID dla Home Assistant

Natywna integracja dla kanałów udostępnionych przez **serwer SUPLA, identyfikator dostępu i jego hasło**. Nie wymaga konta właściciela, tokenu REST, MQTT ani osobnego kontenera. Łączy się bezpośrednio z serwerem SUPLA po TLS i dostaje aktualizacje stanu bez pollingu.

## Instalacja i parowanie

1. Skopiuj `custom_components/supla_access_id` do katalogu konfiguracji Home Assistanta, np. `/config/custom_components/supla_access_id`. Nie kopiuj całego repozytorium. Zrestartuj HA. Po opublikowaniu repozytorium na GitHubie można je też dodać w HACS jako własne repozytorium typu **Integration**.
2. W HA: **Ustawienia → Urządzenia i usługi → Dodaj integrację → SUPLA Access ID**. Podaj nazwę hosta bez `https://`, identyfikator i hasło. Domyślny port TLS: `2016`.
3. Właściciel w SUPLA Cloud powinien chwilowo włączyć **rejestrację nowych klientów / aplikacji**, nie rejestrację urządzeń I/O. Integrację można dodać wcześniej; spróbuje ponownie automatycznie, nie generując nowego klienta przy każdej próbie. W SUPLA Cloud klient zgłosi się jako `Home Assistant (Access ID)`.
4. Gdy klient się zarejestruje, wybierz **Konfiguruj** przy integracji i zaznacz kanały, które mają zostać dodane do HA. Dopóki ich nie wybierzesz, integracja nie udostępnia sterowania. Jeśli lista jest pusta, sprawdź stan rejestracji, dostęp do lokalizacji i odmowy w dzienniku HA (`custom_components.supla_access_id.client`). Odmowa SUPLA `17` oznacza zamknięte okno rejestracji klientów.

Hasło, wybór kanałów i GUID klienta są zapisane w konfiguracji HA. W kontenerze zachowaj wolumen `/config` i jego kopie zapasowe. Restart lub aktualizacja z tym samym `/config` nie wymaga ponownego parowania, o ile dostęp nie został cofnięty. Zmiana hasła w menu **Ponownie skonfiguruj** również zachowuje GUID. Usunięcie wpisu integracji i dodanie go od nowa tworzy nowego klienta. Nie uruchamiaj dwóch instancji HA z kopią tego samego wpisu jednocześnie. Nie publikuj plików `.storage` ani hasła.

Możesz dodać kilka wpisów **SUPLA Access ID**, również dla tego samego serwera. Każdy identyfikator ma własny GUID i wybór kanałów. HA odrzuci ponowne dodanie tej samej kombinacji serwera, portu i identyfikatora; przy zmianie hasła użyj **Ponownie skonfiguruj**. Jeżeli dwa identyfikatory widzą to samo urządzenie, wybierz ten kanał tylko w jednym wpisie, żeby nie tworzyć dwóch encji do sterowania nim.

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

## Test lokalny

```sh
uv run --python 3.13 --with pytest-homeassistant-custom-component==0.13.315 \
  python -m pytest -q tests/test_integration.py
```

Testy używają lokalnego serwera TLS i nie połączą się z prawdziwym urządzeniem. Format pakietów: [SUPLA SRPC, `proto.h`](https://github.com/SUPLA/supla-core/blob/18abf34ca321b3bdad247dc5a92500791fc07ef5/supla-common/proto.h).
