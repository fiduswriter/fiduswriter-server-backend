"""
Selenium tests for two-factor authentication functionality.
"""

from testing.live_server import ChannelsLiveServerTestCase
from django.contrib.auth import get_user_model

from testing.selenium_helper import SeleniumHelper
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException
import pyotp
import time
import datetime


class TwoFactorTests(SeleniumHelper, ChannelsLiveServerTestCase):
    """Test suite for two-factor authentication features."""

    def setUp(self):
        super().setUp()
        # Create test users
        self.user1 = self.create_user(
            username="testuser1",
            email="test1@example.com",
            passtext="testpass123",
        )
        self.user2 = self.create_user(
            username="testuser2",
            email="test2@example.com",
            passtext="testpass456",
        )

        # Setup drivers
        drivers_info = self.get_drivers(1)
        self.clients = drivers_info["clients"]
        self.drivers = drivers_info["drivers"]
        self.wait_time = drivers_info["wait_time"]

        # Login user for profile access tests
        self.login_user(self.user1, self.drivers[0], self.clients[0])

        # Navigate to profile page
        self.drivers[0].get(f"{self.live_server_url}/user/profile/")

        # Wait for profile page to load
        WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-wrapper"))
        )

    def open_two_factor_setup(self, driver):
        """Flip the two-factor BooleanSwitch in the profile dialog.

        Depending on the current state this opens the setup dialog (disabled)
        or the disable dialog (enabled). The switch's <input> is visually
        hidden behind its track (opacity 0, not display:none), which is why a
        native Selenium click reports it as not interactable; the click is
        dispatched on the input instead. To keep that from silently clicking
        away a switch that is genuinely hidden or disabled, assert first that
        the visible track is rendered and the input is enabled.
        """
        switch = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "setup-two-factor"))
        )
        WebDriverWait(driver, self.wait_time).until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, "label[for='setup-two-factor']")
            )
        )
        self.assertTrue(switch.is_enabled())
        self.assertFalse(
            driver.execute_script(
                "return getComputedStyle(arguments[0]).display === 'none';",
                switch,
            )
        )
        driver.execute_script("arguments[0].click();", switch)

    def enter_two_factor_code(self, driver, code, input_id="two-factor-code"):
        """Type a code into the one-time-code field.

        The field fires its verification request by itself once six digits are
        in place, so there is no verify button to click.
        """
        code_input = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, input_id))
        )
        code_input.clear()
        code_input.send_keys(code)

    def wait_for_profile_page(self, driver):
        """Wait for the profile host page after a dialog-triggered reload."""
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-wrapper"))
        )

    def two_factor_status(self):
        """Read the two-factor status through the API."""
        response = self.clients[0].post(
            "/api/user/two-factor/status/",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        return response.json()

    def enable_two_factor(self, driver):
        """Enable 2FA through the profile dialog and return the TOTP object.

        Waits out the profile page reload that follows the successful
        verification, so the driver is back on a loaded profile page.
        """
        self.open_two_factor_setup(driver)

        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-setup-dialog"))
        )

        secret_element = WebDriverWait(driver, self.wait_time).until(
            EC.visibility_of_element_located(
                (By.CLASS_NAME, "two-factor-secret")
            )
        )
        secret_code = secret_element.text.strip()
        self.assertGreater(
            len(secret_code),
            0,
            f"empty secret shown: "
            f"{driver.find_element(By.CLASS_NAME, 'two-factor-secret').get_attribute('outerHTML')}",
        )
        totp = pyotp.TOTP(secret_code)

        # Verify with retries: a code typed at the very end of a time window
        # can be rejected by the server's clock, and django_otp rejects any
        # code at or before the last verified step, so a failed attempt is
        # retried in the next window while the dialog stays open.
        for attempt in range(3):
            self.enter_two_factor_code(driver, totp.now())
            try:
                # After successful verification the one-time recovery codes
                # are shown once; clicking 'Done' dismisses the dialog and
                # reloads the page, after which the switch comes back checked.
                done_button = WebDriverWait(driver, self.wait_time).until(
                    EC.element_to_be_clickable(
                        (
                            By.XPATH,
                            '//*[@id="two-factor-recovery-codes-dialog"]'
                            '/ancestor::div[contains(@class, "fw-dialog")]'
                            '//button[normalize-space()="Done"]',
                        )
                    )
                )
                done_button.click()
                WebDriverWait(driver, self.wait_time).until(
                    EC.presence_of_element_located(
                        (By.CSS_SELECTOR, "#setup-two-factor:checked")
                    )
                )
                return totp
            except TimeoutException:
                if attempt == 2:
                    raise
                self.wait_for_next_totp_window()

    def wait_for_next_totp_window(self):
        """Sleep until the next 30-second TOTP window begins.

        django_otp remembers the last verified timestep; reusing a code from
        the same window is rejected as a replay.
        """
        seconds_into_window = int(datetime.datetime.now().timestamp()) % 30
        time.sleep(30 - seconds_into_window + 1)

    def test_two_factor_status_check(self):
        """Test checking two-factor authentication status."""
        # Initial status should be disabled
        response = self.clients[0].post(
            "/api/user/two-factor/status/",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertFalse(data["enabled"])

    def test_two_factor_setup_flow(self):
        """Test the complete flow of setting up two-factor authentication."""
        # Flip the switch to open the setup dialog
        self.open_two_factor_setup(self.drivers[0])

        # Check that dialog elements are present
        dialog = WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-setup-dialog"))
        )
        self.assertIsNotNone(dialog)

        # Check QR code container
        qr_container = self.drivers[0].find_element(
            By.CLASS_NAME, "two-factor-qr-container"
        )
        self.assertIsNotNone(qr_container)

        # Check secret key is displayed
        secret_code = WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.visibility_of_element_located(
                (By.CLASS_NAME, "two-factor-secret")
            )
        )
        self.assertIsNotNone(secret_code)
        secret_key = secret_code.text.strip()

        # Verify secret key format (base32 - uppercase letters and numbers 2-7)
        # Standard base32 uses A-Z and 2-7, typically 32 characters with padding
        self.assertGreater(
            len(secret_key),
            0,
            "empty secret shown: " f"{secret_code.get_attribute('outerHTML')}",
        )
        self.assertTrue(
            all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567=" for c in secret_key),
            f"Secret key contains invalid base32 characters: {secret_key}",
        )

        # Enter a valid TOTP code; the field verifies it as soon as the sixth
        # digit is typed. The recovery codes dialog then asks to be
        # dismissed with 'Done', which reloads the profile page.
        totp = pyotp.TOTP(secret_key)
        self.enter_two_factor_code(self.drivers[0], totp.now())

        done_button = WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    '//*[@id="two-factor-recovery-codes-dialog"]'
                    '/ancestor::div[contains(@class, "fw-dialog")]'
                    '//button[normalize-space()="Done"]',
                )
            )
        )
        done_button.click()
        self.wait_for_profile_page(self.drivers[0])
        enabled_status = WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.visibility_of_element_located(
                (By.ID, "two-factor-enabled-status")
            )
        )
        self.assertIsNotNone(enabled_status)

        # Verify via API
        data = self.two_factor_status()
        self.assertTrue(data["enabled"])

    def test_two_factor_invalid_code(self):
        """Test that invalid codes are rejected during setup."""
        # Start setup process
        self.open_two_factor_setup(self.drivers[0])

        WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-setup-dialog"))
        )

        # Enter invalid code
        self.enter_two_factor_code(self.drivers[0], "000000")

        # Wait for the error alert to appear — the server returns 400 and the
        # frontend's error handling calls addAlert("error", …).
        error_alert = WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ".alerts-error"))
        )
        self.assertIsNotNone(error_alert)

        # Verify that dialog is still open (error occurred)
        dialog = self.drivers[0].find_element(By.ID, "two-factor-setup-dialog")
        self.assertIsNotNone(dialog)

        # Check that 2FA is still disabled
        data = self.two_factor_status()
        self.assertFalse(data["enabled"])

    def test_two_factor_disable(self):
        """Test disabling two-factor authentication."""
        driver = self.drivers[0]
        totp = self.enable_two_factor(driver)

        # Verify 2FA is enabled
        data = self.two_factor_status()
        self.assertTrue(data["enabled"])

        # Now disable it: flipping the same switch off opens the disable flow.
        self.open_two_factor_setup(driver)

        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.ID, "two-factor-disable-dialog")
            )
        )

        # Step-up re-authentication: enter account password and a fresh
        # TOTP code. Wait for the next time step to avoid the server-side
        # replay guard (codes at or before the last verified step are
        # rejected).
        self.wait_for_next_totp_window()

        password_input = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.ID, "two-factor-disable-password")
            )
        )
        password_input.clear()
        password_input.send_keys("testpass123")

        # The disable dialog verifies once the code is complete.
        self.enter_two_factor_code(
            driver, totp.now(), input_id="two-factor-disable-code"
        )

        # The dialog closes and reloads the page; the switch comes back
        # unchecked.
        self.wait_for_profile_page(driver)
        WebDriverWait(driver, self.wait_time).until(
            EC.visibility_of_element_located(
                (By.ID, "two-factor-disabled-status")
            )
        )

        # Verify 2FA is disabled
        data = self.two_factor_status()
        self.assertFalse(data["enabled"])

    def test_two_factor_login_flow(self):
        """Test login with two-factor authentication enabled."""
        driver = self.drivers[0]
        # Enable 2FA for user2
        self.login_user(self.user2, driver, self.clients[0])
        driver.get(f"{self.live_server_url}/user/profile/")
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-wrapper"))
        )

        totp = self.enable_two_factor(driver)

        # Logout
        self.logout_user(driver, self.clients[0])

        # Try to login
        driver.get(f"{self.live_server_url}/")

        # Enter username and password
        login_input = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "id-login"))
        )
        login_input.send_keys("testuser2")

        password_input = driver.find_element(By.ID, "id-password")
        password_input.send_keys("testpass456")

        submit_btn = driver.find_element(By.ID, "login-submit")
        submit_btn.click()

        # The login page reveals the two-factor code field inline.
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-code"))
        )

        # Always use a fresh window to avoid replay rejection in CI
        self.wait_for_next_totp_window()

        # Generate code and verify it's valid locally before using it
        fresh_code = totp.now()
        # Double-check the code is valid with a larger tolerance window for CI
        self.assertTrue(
            totp.verify(fresh_code, valid_window=2),
            f"Generated code {fresh_code} is not valid locally",
        )

        # The field completes the login as soon as six digits are entered.
        self.enter_two_factor_code(driver, fresh_code)

        # Wait for the logged-in dashboard
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "user-preferences"))
        )

        # Verify we're logged in by checking we can access a protected page
        driver.get(f"{self.live_server_url}/user/profile/")

        # If we can see the profile page, login was successful
        self.wait_for_profile_page(driver)

        # Also verify that the 2FA status shows as enabled on the profile page
        two_fa_status = WebDriverWait(driver, self.wait_time).until(
            EC.visibility_of_element_located(
                (By.ID, "two-factor-enabled-status")
            )
        )
        self.assertIsNotNone(two_fa_status)

    def test_two_factor_login_invalid_code(self):
        """Test login with invalid 2FA code."""
        driver = self.drivers[0]
        # Enable 2FA for user2
        self.login_user(self.user2, driver, self.clients[0])
        driver.get(f"{self.live_server_url}/user/profile/")
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-wrapper"))
        )

        self.enable_two_factor(driver)

        # Logout
        self.logout_user(driver, self.clients[0])

        # Try to login
        driver.get(f"{self.live_server_url}/")

        login_input = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "id-login"))
        )
        login_input.send_keys("testuser2")

        password_input = driver.find_element(By.ID, "id-password")
        password_input.send_keys("testpass456")

        submit_btn = driver.find_element(By.ID, "login-submit")
        submit_btn.click()

        # Wait for the inline two-factor field
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-code"))
        )

        # Enter invalid code (the field auto-submits once six digits are in)
        self.enter_two_factor_code(driver, "000000")

        # Wait for the error alert — the server returns 400 for the bad
        # code and the frontend shows the alert while keeping the field on
        # the page.
        error_alert = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ".alerts-error"))
        )
        self.assertIsNotNone(error_alert)

        # The field should still be there for another attempt
        code_input = driver.find_element(By.ID, "two-factor-code")
        self.assertIsNotNone(code_input)

        # And the browser must still be on the login page, not logged in
        self.assertIsNotNone(driver.find_element(By.ID, "id-login"))

    def test_two_factor_multiple_failed_attempts(self):
        """Test that each failed 2FA login attempt shows an error and keeps the
        field available. There is intentionally no lockout mechanism — this
        test verifies the per-attempt rejection behaviour."""
        driver = self.drivers[0]
        # Enable 2FA
        self.login_user(self.user2, driver, self.clients[0])
        driver.get(f"{self.live_server_url}/user/profile/")
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-wrapper"))
        )

        self.enable_two_factor(driver)

        # Logout
        self.logout_user(driver, self.clients[0])

        # Try to login with failed 2FA attempts
        driver.get(f"{self.live_server_url}/")

        login_input = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "id-login"))
        )
        login_input.send_keys("testuser2")

        password_input = driver.find_element(By.ID, "id-password")
        password_input.send_keys("testpass456")

        submit_btn = driver.find_element(By.ID, "login-submit")
        submit_btn.click()

        # Wait for the inline two-factor field
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-code"))
        )

        # Make 3 failed attempts; each one must add an error alert and leave
        # the field on the page so the user can try again.
        for i in range(3):
            self.enter_two_factor_code(driver, "000000")

            # Each bad code must add another error alert.
            WebDriverWait(driver, self.wait_time).until(
                lambda d, attempts=i + 1: len(
                    d.find_elements(By.CSS_SELECTOR, ".alerts-error")
                )
                >= attempts
            )

            # The code field must stay on the page so the user can retry.
            code_input = driver.find_element(By.ID, "two-factor-code")
            self.assertIsNotNone(
                code_input,
                f"Expected two-factor field to stay available after attempt {i + 1}.",
            )

    def test_two_factor_code_format_validation(self):
        """Test that the code field only accepts digits and never submits an
        incomplete code."""
        driver = self.drivers[0]
        self.open_two_factor_setup(driver)

        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-setup-dialog"))
        )

        # Non-digits are rejected while typing; the field keeps only digits.
        self.enter_two_factor_code(driver, "12a34")
        code_input = driver.find_element(By.ID, "two-factor-code")
        self.assertEqual(code_input.get_attribute("value"), "1234")

        time.sleep(1)

        # An incomplete code is never verified: still disabled, no success.
        data = self.two_factor_status()
        self.assertFalse(data["enabled"])
        self.assertEqual(
            len(driver.find_elements(By.CSS_SELECTOR, ".alerts-success")),
            0,
        )

        # The dialog is still open.
        dialog = driver.find_element(By.ID, "two-factor-setup-dialog")
        self.assertIsNotNone(dialog)

    def test_two_factor_qr_code_generation(self):
        """Test that QR code is properly generated."""
        self.open_two_factor_setup(self.drivers[0])

        # Check QR code canvas element (generated by qrcode library)
        qr_canvas = WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".two-factor-qr-container canvas")
            )
        )
        self.assertIsNotNone(qr_canvas)

        # Verify canvas has content (width and height should be set)
        width = qr_canvas.get_attribute("width")
        height = qr_canvas.get_attribute("height")
        self.assertGreater(int(width), 0)
        self.assertGreater(int(height), 0)

    def test_two_factor_totp_codes_change_over_time(self):
        """Test that TOTP codes change over time."""
        self.open_two_factor_setup(self.drivers[0])

        WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.presence_of_element_located((By.ID, "two-factor-setup-dialog"))
        )

        secret_element = WebDriverWait(self.drivers[0], self.wait_time).until(
            EC.visibility_of_element_located(
                (By.CLASS_NAME, "two-factor-secret")
            )
        )
        secret_code = secret_element.text.strip()
        totp = pyotp.TOTP(secret_code)

        code1 = totp.now()
        time.sleep(31)  # Wait for next time window
        code2 = totp.now()

        # Codes should be different
        self.assertNotEqual(code1, code2)

        # The second code should be valid now
        self.assertTrue(totp.verify(code2))

        # Both should be 6 digits
        self.assertEqual(len(code1), 6)
        self.assertEqual(len(code2), 6)

    def tearDown(self):
        """Clean up after tests."""
        try:
            # Logout users
            for driver in self.drivers:
                try:
                    driver.delete_cookie("sessionid")
                    self.leave_site(driver)
                except Exception:
                    pass  # Ignore errors during cleanup

            # Clean up test users
            User = get_user_model()
            User.objects.filter(
                username__in=["testuser1", "testuser2"]
            ).delete()
        finally:
            # Always call parent tearDown
            super().tearDown()
            # Explicitly quit drivers to ensure browser windows close
            for driver in self.drivers:
                try:
                    driver.quit()
                except Exception:
                    pass
