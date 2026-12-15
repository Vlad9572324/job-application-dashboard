from playwright.sync_api import expect


def test_remote_it_filter_badge_and_control_are_global(ui):
    ui.state['config']['remote_it_only'] = True
    ui.open()
    checkbox = ui.page.locator('.smart-filter-cb[data-key="remote_it_only"]').first
    expect(checkbox).to_be_checked()
    expect(checkbox).to_be_enabled()
    expect(ui.page.locator('#hdr-filters')).to_contain_text('ИТ · только удалёнка')
    checkbox.evaluate('el => { el.checked = false; el.dispatchEvent(new Event("change")); }')
    ui.page.wait_for_timeout(100)
    assert any(cmd.get('key') == 'remote_it_only' and cmd.get('value') is False for cmd in ui.commands)
    assert ui.page_errors == []


def test_old_backend_cannot_toggle_unknown_scope(ui):
    ui.state['config'].pop('remote_it_only', None)
    ui.open()
    expect(ui.page.locator('.smart-filter-cb[data-key="remote_it_only"]').first).to_be_disabled()
    assert ui.commands == []

def test_location_filters_load_country_ids_and_send_selection(ui):
    ui.state["config"].update(
        local_country_only=True,
        local_country_id="1",
        relocation_country_only=True,
        relocation_country_ids=["2"],
    )
    ui.set_response("GET", "/api/areas/countries", {
        "ok": True,
        "countries": [{"id": "1", "name": "Country A"}, {"id": "2", "name": "Country B"}],
    })
    ui.open()
    local = ui.page.locator(".scope-country-select").first
    destinations = ui.page.locator(".scope-country-multi").first
    expect(local).to_have_value("1")
    expect(destinations).to_have_values(["2"])

    ui.page.evaluate("document.querySelector('.scope-country-select').closest('details').open = true")
    local.select_option("2")
    ui.page.wait_for_timeout(100)
    assert {"type": "set_config", "key": "local_country_id", "value": "2"} in ui.commands
    assert ui.page_errors == []

def test_location_country_select_is_not_clobbered_by_ws_ticks_while_focused(ui):
    ui.state["config"].update(
        local_country_only=True,
        local_country_id="1",
        relocation_country_only=True,
        relocation_country_ids=["1"],
    )
    ui.set_response("GET", "/api/areas/countries", {
        "ok": True,
        "countries": [
            {"id": "1", "name": "Country A"},
            {"id": "2", "name": "Country B"},
            {"id": "3", "name": "Country C"},
        ],
    })
    ui.open()
    ui.page.evaluate("document.querySelector('.scope-country-multi').closest('details').open = true")
    destinations = ui.page.locator(".scope-country-multi").first
    expect(destinations).to_have_values(["1"])

    destinations.focus()
    destinations.select_option(["2", "3"])
    # Simulate stale WS snapshots arriving before the backend echoes the new config.
    ui.push_state()
    ui.push_state()
    ui.page.wait_for_timeout(150)

    expect(destinations).to_have_values(["2", "3"])
    assert {"type": "set_config", "key": "relocation_country_ids", "value": ["2", "3"]} in ui.commands
    assert ui.page_errors == []
