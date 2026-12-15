"""Tabler controls remain keyboard-operable after snapshot/DOM updates."""
from playwright.sync_api import expect


def test_tabs_and_sorting_use_keyboard_buttons(ui, page):
    ui.open()
    tab = page.locator('.tab[data-tab="applied"]')
    expect(tab).to_have_js_property('tagName', 'BUTTON')
    tab.focus()
    page.keyboard.press('Enter')
    expect(page.locator('#panel-applied')).to_be_visible()
    sort = page.locator('#panel-applied .sort-th button').first
    sort.focus()
    page.keyboard.press('Space')
    expect(sort.locator('..')).to_have_attribute('aria-sort', 'ascending')
    page.keyboard.press('Space')
    expect(sort.locator('..')).to_have_attribute('aria-sort', 'descending')


def test_dynamic_buttons_keep_variant_and_profile_color(ui, page):
    ui.open()
    page.evaluate("""() => {
      const b = document.createElement('button');
      b.id = 'tabler-test';
      b.className = 'btn btn-sm btn-outline-danger';
      b.style.color = 'red';
      b.style.setProperty('--tblr-btn-border-color', 'var(--tblr-purple)');
      document.body.append(b);
    }""")
    button = page.locator('#tabler-test')
    expect(button).to_have_attribute('type', 'button')
    assert button.evaluate("b => !b.classList.contains('btn-outline-secondary')")
    assert button.evaluate("b => b.style.color") == ''
    assert button.evaluate("b => b.style.getPropertyValue('--tblr-btn-border-color')") == 'var(--tblr-purple)'
    page.evaluate("document.querySelector('#tabler-test').style.background = 'red'")
    page.wait_for_function("document.querySelector('#tabler-test').style.background === ''")


def test_diagnostics_does_not_nest_controls_in_button(ui, page):
    ui.set_response('GET', '/api/account/0/diagnostics', {
        'red_flags': ['Проверить статус'], 'status': 'active_search',
        'available_statuses': {'active_search': 'Ищу работу'},
    })
    ui.open()
    page.evaluate("_accDiagBadgeApply(0, {red_flags: ['Проверить статус'], status: 'active_search'})")
    container = page.locator('#acc-diagbadge-0')
    trigger = container.locator('button')
    trigger.focus()
    page.keyboard.press('Enter')
    expect(container.locator('select')).to_be_visible()
    assert container.locator('button button, button select').count() == 0
    container.get_by_role('button', name='▲ свернуть').click()
    expect(container.locator('select')).to_have_count(0)
