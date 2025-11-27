import re
from playwright.sync_api import Page, expect

def test_toggle_theme_and_generate_song(page: Page):
    page.goto("http://localhost:5000")

    # 1. Toggle theme and assert data-theme + toast message.
    theme_toggle = page.locator("#theme-toggle")
    html_element = page.locator("html")
    
    # Check initial theme
    expect(html_element).to_have_attribute("data-theme", "dark")
    
    # Toggle to light theme
    theme_toggle.click()
    expect(html_element).to_have_attribute("data-theme", "light")
    
    # Check for toast message
    toast = page.locator(".toast-body")
    expect(toast).to_be_visible()
    expect(toast).to_have_text("Theme changed to Light")
    
    # Toggle back to dark theme
    theme_toggle.click()
    expect(html_element).to_have_attribute("data-theme", "dark")
    expect(toast).to_be_visible()
    expect(toast).to_have_text("Theme changed to Dark")

    # 2. Generate song with short poem (use_diffusion off), assert audio element appears.
    poem_input = page.locator("#poem-input")
    poem_input.fill("This is a short poem.")
    
    generate_button = page.locator("#generate-btn")
    generate_button.click()
    
    # Wait for the audio element to appear
    audio_player = page.locator("#audio-player")
    expect(audio_player).to_be_visible(timeout=60000)
    
    # 3. Enter feedback and click Improve, assert:
    feedback_input = page.locator("#feedback-input")
    feedback_input.fill("make it faster")
    
    improve_button = page.locator("#improve-btn")
    improve_button.click()
    
    # "Musical Control Parameters” shows tempo changed.
    tempo_card = page.locator(".card-body", has_text="Musical Control Parameters")
    expect(tempo_card.locator("dd", has_text=re.compile(r"\d+ bpm"))).to_be_visible(timeout=60000)

    # Badge renders “Fast Fallback Used” on CPU.
    fallback_badge = page.locator(".badge", has_text="Fast Fallback Used")
    expect(fallback_badge).to_be_visible()
