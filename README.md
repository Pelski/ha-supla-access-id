# SUPLA Access ID for Home Assistant

![SUPLA Access ID integration logo](custom_components/supla_access_id/brand/logo.png)

Monitor and control SUPLA devices shared through an **Access ID**. This custom integration uses SUPLA’s native protocol over TLS and receives state changes as they happen. No SUPLA owner account, REST API token, MQTT broker, or separate service is required.

<!-- ha-marketplace:exclude-start -->

[![Open SUPLA Access ID in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Pelski&repository=ha-supla-access-id&category=integration)

## Installation

Requires **Home Assistant 2026.2 or later**.
Bundled branding appears in Home Assistant 2026.3 and later.

### Home Assistant 2026.11 and later: Marketplace

The built-in Marketplace replaces HACS. There is no separate store to install.

1. As an administrator, open **Settings → Marketplace** and accept the community content notice.
2. Select **Add from link** and enter `https://github.com/Pelski/ha-supla-access-id`. Connect GitHub if prompted.
3. Select **Add**. If prompted for a content type, select **Integration**.
4. Open **SUPLA Access ID** and select **Install**. Restart Home Assistant if prompted.

See the [Home Assistant Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/#custom-repositories).

### Home Assistant 2026.2–2026.10: HACS

In HACS, open **⋮ → Custom repositories**. Add `https://github.com/Pelski/ha-supla-access-id` with the **Integration** category. Download **SUPLA Access ID**, then restart Home Assistant. See the [HACS documentation](https://www.hacs.xyz/docs/faq/custom_repositories/).

### Manual installation

Copy [`custom_components/supla_access_id`](custom_components/supla_access_id) into the `custom_components` directory of your Home Assistant configuration. The manifest should be at `/config/custom_components/supla_access_id/manifest.json` on a standard installation. Restart Home Assistant.

<!-- ha-marketplace:exclude-end -->

## Configuration

[![Start setting up SUPLA Access ID in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=supla_access_id)

1. Open **Settings → Devices & services → Add integration → SUPLA Access ID**. Enter the SUPLA server hostname (without `https://`), Access ID, and password. The default TLS port is `2016`. Set an optional **Name** to distinguish this connection from others.
2. In SUPLA Cloud, the account owner must temporarily enable **registration of new clients**, not registration of I/O devices. Home Assistant retries automatically until it can register as `Home Assistant (Access ID)`. Once registered, the owner can close the registration window.
3. Open **Configure** on the integration entry and select the channels to expose in Home Assistant. Unselected channels do not create entities.

Multiple Access IDs can be configured, including on the same server. Each entry has its own client GUID and channel selection. If two IDs expose the same channel, select it in only one entry to avoid duplicate entities.

To rename an existing connection, open the integration page and select **⋮ → Rename** on the entry. Renaming does not change the client GUID or device and entity IDs.

Home Assistant stores credentials, channel selections, and the client GUID in its configuration directory. Keep that directory across restarts and upgrades. **Reconfigure** changes the password without replacing the GUID; deleting and re-adding the entry creates a new client that must register again. Do not publish `.storage` files or run two instances with the same copied client configuration.

## Supported channels

| SUPLA channel | Home Assistant entity | Capabilities |
| --- | --- | --- |
| Gates and garage doors | `cover` | Separate open and close commands; state from the primary contact sensor |
| Roller shutters and roof windows | `cover` | Open, close, stop, and set position |
| Light switches | `light` | On/off |
| Outlets, relays, and staircase timers | `switch` | On/off |
| Door, window, and gate contacts | `binary_sensor` | Contact state |
| Temperature and humidity sensors | `sensor` | One entity per measurement |

A gate contact distinguishes **closed** from **not closed**; it does not report how far the gate is open. If the primary contact state is unknown, the integration does not send movement commands or fall back to a toggle pulse. When both primary and partial-opening contacts are configured, the Access ID must be able to see the primary contact channel. It does not need to be selected as a separate entity in Home Assistant.

Scenes, groups, locks, HVAC, meters, dimming, and RGB controls are not supported. Selecting a channel does not grant additional SUPLA permissions.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Registration rejected (`17`) | Confirm that SUPLA Cloud still allows registration of new **clients**. |
| No channels listed | Confirm that the client has registered and the Access ID includes the device’s location. Check the `custom_components.supla_access_id.client` logger. |
| Gate state is unknown | Check that the primary contact is configured, online, and visible to the Access ID when a partial-opening contact is also configured. |

## Releases

Successful validation of a push to `main` automatically publishes a GitHub Release. The first release is `2026.12.1`; subsequent releases increment the last number. Each release tag contains its matching integration manifest. The release workflow does not push version-only commits to `main`.

## Development

```sh
uv run --python 3.13 --with pytest-homeassistant-custom-component==0.13.315 \
  python -m pytest -q tests/test_integration.py
```

Tests use a local TLS server; they do not contact SUPLA Cloud or operate devices. The wire format is defined in [SUPLA Core’s `proto.h`](https://github.com/SUPLA/supla-core/blob/18abf34ca321b3bdad247dc5a92500791fc07ef5/supla-common/proto.h).

## License

This project is distributed under the [GNU General Public License, version 2 or later](LICENSE). The SRPC implementation is based on the protocol definitions from [SUPLA Core](https://github.com/SUPLA/supla-core), which are provided under GPL-2.0-or-later by AC SOFTWARE SP. Z O.O.
