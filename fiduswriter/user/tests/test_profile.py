import time
import os

from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from testing.live_server import ChannelsLiveServerTestCase
from testing.selenium_helper import SeleniumHelper
from selenium.common.exceptions import StaleElementReferenceException

from testing.mail import get_outbox, empty_outbox, delete_outbox
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import override_settings

MAIL_STORAGE_NAME = "user_profile"


@override_settings(MAIL_STORAGE_NAME=MAIL_STORAGE_NAME)
@override_settings(EMAIL_BACKEND="testing.mail.EmailBackend")
class ProfileTest(SeleniumHelper, ChannelsLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        driver_data = cls.get_drivers(1)
        cls.driver = driver_data["drivers"][0]
        cls.client = driver_data["clients"][0]
        cls.driver.implicitly_wait(driver_data["wait_time"])
        cls.wait_time = driver_data["wait_time"]

    @classmethod
    def tearDownClass(cls):
        try:
            cls.driver.quit()
            delete_outbox(MAIL_STORAGE_NAME)
        finally:
            super().tearDownClass()

    def setUp(self):
        self.base_url = self.live_server_url
        self.verificationErrors = []
        self.accept_next_alert = True
        empty_outbox(
            MAIL_STORAGE_NAME
        )  # Clear any emails left from a previous run
        self.user = self.create_user(
            username="Yeti", email="yeti@snowman.com", passtext="otter1"
        )
        self.login_user(self.user, self.driver, self.client)

    def tearDown(self):
        empty_outbox(MAIL_STORAGE_NAME)
        self.assertEqual([], self.verificationErrors)
        return super().tearDown()

    def assertInfoAlert(self, message):
        i = 0
        message_found = False
        max_attempts = max(100, int(self.wait_time / 0.1))
        while i < max_attempts:
            i = i + 1
            try:
                if (
                    self.driver.find_element(
                        By.CSS_SELECTOR,
                        "body #fw-alerts-outer-wrapper .alerts-info",
                    ).text
                    == message
                ):
                    message_found = True
                    break
                else:
                    time.sleep(0.1)
                    continue
            except (StaleElementReferenceException, NoSuchElementException):
                time.sleep(0.1)
                continue
        self.assertTrue(message_found)

    def open_profile_dialog(self):
        """Open the "Configure profile" tab dialog through the site menu."""
        self.driver.find_element(By.ID, "preferences-btn").click()
        self.driver.find_element(By.CSS_SELECTOR, ".fw-avatar-card").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-dialog"))
        )

    def open_profile_tab(self, tab_id):
        """Switch the profile dialog to one of its tabs."""
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, f".fw-tabs-nav a[href='#{tab_id}']")
            )
        ).click()
        # Panels of inactive tabs stay in the DOM but are hidden; wait until
        # this one can be interacted with.
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, f"#{tab_id}"))
        )

    def select_language(self, value):
        """Pick a language option from the profile dialog.

        Saving a language change reloads the page and redraws the panel, so
        the <select> handle goes stale; WebDriverWait re-finds it on every
        attempt (it retries on stale/missing element errors).
        """

        def pick(driver):
            select = driver.find_element(By.ID, "language")
            select.find_element(
                By.CSS_SELECTOR, f"option[value='{value}']"
            ).click()
            return True

        WebDriverWait(self.driver, self.wait_time).until(pick)

    def click_submit_profile(self):
        """Click the dialog's primary button (enabled once the form is dirty)."""
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "submit-profile"))
        ).click()

    def click_topmost(self, by, selector):
        """Native-click an element only when it is genuinely clickable.

        element_to_be_clickable covers displayed+enabled; the extra
        elementFromPoint check makes sure nothing (an alert, a dialog
        overlay, a backdrop) sits on top of it. A raw JavaScript click would
        silently click buttons that are hidden or covered on purpose, which
        can hide real bugs — so it is not used in this suite.
        """
        element = WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((by, selector))
        )
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: driver.execute_script(
                """
                const el = arguments[0];
                const rect = el.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) {
                    return false;
                }
                const top = document.elementFromPoint(
                    rect.left + rect.width / 2,
                    rect.top + rect.height / 2
                );
                return top === el || el.contains(top) || (top && top.contains(el));
                """,
                element,
            )
        )
        element.click()

    def test_edit_profile(self):
        User = get_user_model()
        driver = self.driver
        driver.get(self.base_url + "/")
        self.open_profile_dialog()
        driver.find_element(By.ID, "first_name").clear()
        driver.find_element(By.ID, "first_name").send_keys("Snowman")
        driver.find_element(By.ID, "last_name").clear()
        driver.find_element(By.ID, "last_name").send_keys("Yeti")
        # Saving keeps the dialog open (no page reload any more).
        self.click_submit_profile()
        self.assertInfoAlert("Profile saved.")
        driver.find_element(By.ID, "fw-edit-profile-pwd").click()
        driver.find_element(By.ID, "old-password-input").clear()
        driver.find_element(By.ID, "old-password-input").send_keys("otter1")
        driver.find_element(By.ID, "new-password-input1").clear()
        driver.find_element(By.ID, "new-password-input1").send_keys("otter2")
        driver.find_element(By.ID, "new-password-input2").clear()
        driver.find_element(By.ID, "new-password-input2").send_keys("otter2")
        time.sleep(1)
        self.click_topmost(
            By.XPATH,
            "//div[@id='fw-change-pwd-dialog']/following-sibling::div[contains(@class,'fw-dialog-buttonpane')]//button[contains(@class,'fw-dark')]",
        )
        # The server validates the password; wait for the error instead of
        # relying on a fixed delay, which is too short under load.
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: d.find_element(
                By.ID, "fw-password-change-error"
            ).text.strip()
            != ""
        )
        self.assertEqual(
            driver.find_element(By.ID, "fw-password-change-error").text,
            "This password is too short. It must contain at least 12 characters.",
        )
        driver.find_element(By.ID, "new-password-input1").clear()
        driver.find_element(By.ID, "new-password-input1").send_keys(
            "otter1234567"
        )
        driver.find_element(By.ID, "new-password-input2").clear()
        driver.find_element(By.ID, "new-password-input2").send_keys(
            "otter1234567"
        )
        self.click_topmost(
            By.XPATH,
            "//div[@id='fw-change-pwd-dialog']/following-sibling::div[contains(@class,'fw-dialog-buttonpane')]//button[contains(@class,'fw-dark')]",
        )
        self.assertInfoAlert("The password has been changed.")
        driver.find_element(By.ID, "fw-edit-profile-pwd").click()
        driver.find_element(By.ID, "old-password-input").clear()
        driver.find_element(By.ID, "old-password-input").send_keys(
            "otter1234567"
        )
        driver.find_element(By.ID, "new-password-input1").clear()
        driver.find_element(By.ID, "new-password-input1").send_keys(
            "BigPassword123!"
        )
        driver.find_element(By.ID, "new-password-input2").clear()
        driver.find_element(By.ID, "new-password-input2").send_keys(
            "BigPassword123!"
        )
        self.click_topmost(
            By.XPATH,
            "//div[@id='fw-change-pwd-dialog']/following-sibling::div[contains(@class,'fw-dialog-buttonpane')]//button[contains(@class,'fw-dark')]",
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, "#fw-change-pwd-dialog")
            )
        )
        # The profile dialog does not reload the page on save; reopen it to
        # check the values persisted.
        driver.get(self.base_url + "/")
        self.open_profile_dialog()
        try:
            self.assertEqual(
                "Yeti",
                driver.find_element(By.ID, "last_name").get_attribute("value"),
            )
        except AssertionError as e:
            self.verificationErrors.append(str(e))
        try:
            self.assertEqual(
                "Snowman",
                driver.find_element(By.ID, "first_name").get_attribute(
                    "value"
                ),
            )
        except AssertionError as e:
            self.verificationErrors.append(str(e))
        try:
            self.assertEqual(
                "Yeti",
                driver.find_element(By.ID, "username").get_attribute("value"),
            )
        except AssertionError as e:
            self.verificationErrors.append(str(e))

        # Test avatar upload
        self.open_profile_tab("profile-tab-avatar")
        self.assertEqual(
            len(driver.find_elements(By.CSS_SELECTOR, "#profile-avatar img")),
            0,
        )
        driver.find_element(By.ID, "edit-avatar-btn").click()
        self.click_topmost(
            By.XPATH,
            '//*[contains(@class, "fw-content-menu-item")][normalize-space()="Change picture"]',
        )

        image_path = os.path.join(
            settings.PROJECT_PATH, "document/tests/uploads/image.png"
        )
        driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog input[type=file]"
        ).send_keys(image_path)
        self.click_topmost(
            By.CSS_SELECTOR,
            "#change-avatar-dialog ~ .fw-dialog-buttonpane button.fw-dark",
        )
        self.assertEqual(
            len(driver.find_elements(By.CSS_SELECTOR, "#profile-avatar img")),
            1,
        )
        # The panel was re-rendered by the upload; the avatar tab must still
        # be the shown one (regression guard against @fiduswriter/frontend
        # 0.1.74, where redraws jumped back to the first tab).
        self.click_topmost(By.ID, "edit-avatar-btn")
        self.click_topmost(
            By.XPATH,
            '//*[contains(@class, "fw-content-menu-item")][normalize-space()="Delete picture"]',
        )
        self.click_topmost(
            By.CSS_SELECTOR,
            "#confirmdeletion ~ .fw-dialog-buttonpane button.fw-dark",
        )
        time.sleep(1)
        self.assertEqual(
            len(driver.find_elements(By.CSS_SELECTOR, "#profile-avatar img")),
            0,
        )

        # Test emails
        self.open_profile_tab("profile-tab-emails")
        driver.find_element(By.ID, "add-profile-email").click()
        driver.find_element(By.ID, "new-profile-email").send_keys(
            "yeti@snowman2.com"
        )
        self.click_topmost(
            By.CSS_SELECTOR,
            "#fw-add-email-dialog ~ .fw-dialog-buttonpane button.fw-dark",
        )
        self.assertInfoAlert("Confirmation e-mail sent to: yeti@snowman2.com")
        assert (
            self.driver.find_element(
                By.CSS_SELECTOR,
                ".profile-email-table tbody tr:nth-child(2) .emailaddress",
            ).text
            == "yeti@snowman2.com"
        )
        time.sleep(2)
        outbox = get_outbox(MAIL_STORAGE_NAME)
        self.assertEqual(1, len(outbox))
        # We check that yeti@snowman2.com is not verified and does not have a
        # radio button for primary email account
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR,
                    (
                        ".profile-email-table tbody tr:nth-child(2) .fa-check, "
                        ".profile-email-table tbody tr:nth-child(2) "
                        ".primary-email-radio"
                    ),
                )
            ),
            0,
        )
        urls = self.find_urls(outbox[0].body)
        self.driver.get(urls[0])
        login_title = self.driver.find_element(
            By.CSS_SELECTOR, ".fw-login-title"
        ).text.upper()
        self.assertEqual(login_title, "CONFIRM E-MAIL ADDRESS")
        self.driver.find_element(By.ID, "submit").click()
        # Confirming while logged in lands on the profile dialog again.
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-dialog"))
        )
        self.open_profile_tab("profile-tab-emails")
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR,
                    (
                        ".profile-email-table tbody tr:nth-child(2) .fa-check, "
                        ".profile-email-table tbody tr:nth-child(2) "
                        ".primary-email-radio"
                    ),
                )
            ),
            2,
        )
        self.driver.find_element(
            By.CSS_SELECTOR,
            ".profile-email-table tbody tr:nth-child(2) .primary-email-radio",
        ).click()
        self.click_topmost(
            By.CSS_SELECTOR,
            "#change-primary-email ~ .fw-dialog-buttonpane button.fw-dark",
        )
        self.assertInfoAlert("The primary email has been updated.")
        self.driver.find_element(
            By.CSS_SELECTOR,
            ".profile-email-table tbody tr:nth-child(1) .delete-email",
        ).click()
        self.click_topmost(
            By.CSS_SELECTOR,
            "#fw-confirm-email-dialog ~ .fw-dialog-buttonpane button.fw-dark",
        )
        self.assertInfoAlert("Email successfully deleted!")
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".profile-email-table tbody tr"
                )
            ),
            2,
        )
        driver.find_element(By.ID, "add-profile-email").click()
        driver.find_element(By.ID, "new-profile-email").send_keys(
            "yeti@snowman3.com"
        )
        self.click_topmost(
            By.CSS_SELECTOR,
            "#fw-add-email-dialog ~ .fw-dialog-buttonpane button.fw-dark",
        )
        self.assertInfoAlert("Confirmation e-mail sent to: yeti@snowman3.com")
        assert (
            self.driver.find_element(
                By.CSS_SELECTOR,
                ".profile-email-table tbody tr:nth-child(2) .emailaddress",
            ).text
            == "yeti@snowman3.com"
        )
        time.sleep(2)
        outbox = get_outbox(MAIL_STORAGE_NAME)
        self.assertEqual(2, len(outbox))
        driver.find_element(By.ID, "add-profile-email").click()
        driver.find_element(By.ID, "new-profile-email").send_keys(
            "yeti@snowman4.com"
        )
        self.click_topmost(
            By.CSS_SELECTOR,
            "#fw-add-email-dialog ~ .fw-dialog-buttonpane button.fw-dark",
        )
        self.assertInfoAlert("Confirmation e-mail sent to: yeti@snowman4.com")
        assert (
            self.driver.find_element(
                By.CSS_SELECTOR,
                ".profile-email-table tbody tr:nth-child(3) .emailaddress",
            ).text
            == "yeti@snowman4.com"
        )
        time.sleep(2)
        outbox = get_outbox(MAIL_STORAGE_NAME)
        self.assertEqual(3, len(outbox))
        # This time we log out first. We should then be redirected to the page
        # that tells us to log in after verification. The profile dialog's
        # overlay covers the site menu, so leave it by loading the dashboard.
        self.driver.get(self.base_url + "/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "preferences-btn"))
        )
        self.driver.find_element(By.ID, "preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.title_is("Login - Fidus Writer")
        )
        urls = self.find_urls(outbox[1].body)
        self.driver.get(urls[0])
        login_title = self.driver.find_element(
            By.CSS_SELECTOR, ".fw-login-title"
        ).text.upper()
        self.assertEqual(login_title, "CONFIRM E-MAIL ADDRESS")
        self.driver.find_element(By.ID, "submit").click()
        time.sleep(1)
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, ".fw-contents.prelogin h1"
            ).text,
            "Thanks for verifying!",
        )
        # This time we log in as a different user and then try to verify the
        # email. This should log us out automatically.
        user2 = self.create_user(
            username="Yeti2", email="yeti@snowman5.com", passtext="otter1"
        )
        self.login_user(user2, self.driver, self.client)
        driver.get(self.base_url + "/")
        urls = self.find_urls(outbox[2].body)
        self.driver.get(urls[0])
        login_title = self.driver.find_element(
            By.CSS_SELECTOR, ".fw-login-title"
        ).text.upper()
        self.assertEqual(login_title, "CONFIRM E-MAIL ADDRESS")
        self.driver.find_element(By.ID, "submit").click()
        time.sleep(1)
        assert (
            self.driver.find_element(
                By.CSS_SELECTOR, ".fw-contents.prelogin h1"
            ).text
            == "Thanks for verifying!"
        )
        # Log in and delete account
        self.login_user(user2, self.driver, self.client)
        self.driver.get(self.base_url + "/")
        driver.find_element(By.ID, "preferences-btn").click()
        driver.find_element(By.CSS_SELECTOR, ".fw-avatar-card").click()
        driver.find_element(By.ID, "delete-account").click()
        driver.find_element(By.ID, "username-confirmation").send_keys("Yeti2")
        driver.find_element(By.ID, "password").send_keys("otter1")
        self.assertEqual(len(User.objects.filter(username="Yeti2")), 1)
        driver.find_element(
            By.XPATH, '//*[normalize-space()="Delete"]'
        ).click()
        time.sleep(1)
        login_header = self.driver.find_elements(
            By.CSS_SELECTOR, "h1.fw-login-title"
        )
        self.assertEqual(len(login_header), 1)
        self.assertEqual(len(User.objects.filter(username="Yeti2")), 0)

    def is_element_present(self, how, what):
        try:
            self.driver.find_element(by=how, value=what)
        except NoSuchElementException:
            return False
        return True

    def open_profile_host_page(self):
        """Open /user/profile/, which renders the profile dialog."""
        self.driver.get(self.base_url + "/user/profile/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-dialog"))
        )

    def save_profile_language_change(self):
        """Save with a changed language and wait for the reload it triggers.

        A language change makes save() call window.location.reload(), which
        destroys and reopens the dialog; without waiting out the reload the
        next interactions would land on the DOM of the outgoing page and the
        reopened dialog would not know about the change.
        """
        dialog = self.driver.find_element(By.ID, "profile-dialog")
        self.click_submit_profile()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.staleness_of(dialog)
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "profile-dialog"))
        )

    def test_language_preference(self):
        User = get_user_model()
        driver = self.driver
        self.open_profile_host_page()
        self.open_profile_tab("profile-tab-language")

        # Find the language dropdown
        language_dropdown = driver.find_element(By.ID, "language")

        # Check if dropdown exists and has options
        self.assertTrue(self.is_element_present(By.ID, "language"))

        # Initially language should be default (empty)
        self.assertEqual(
            language_dropdown.get_attribute("value"),
            "",
            "Initial language should be default (empty)",
        )

        # Change language to German (the save reloads the page)
        self.select_language("de")
        self.save_profile_language_change()
        self.open_profile_tab("profile-tab-language")

        # Check if the language is now German
        select = driver.find_element(By.ID, "language")
        self.assertEqual(
            select.get_attribute("value"),
            "de",
            "Language should be set to German",
        )

        # Change language back to default (reloads the page again)
        self.select_language("")
        self.save_profile_language_change()

        # Check if the user in the database has the updated language
        user = User.objects.get(username="Yeti")
        self.assertEqual(
            user.language, None, "Language should be reset to default (None)"
        )

        # Set language to Spanish
        self.open_profile_tab("profile-tab-language")
        self.select_language("es")
        self.save_profile_language_change()

        # The reload lands in Spanish.
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: d.execute_script("return document.documentElement.lang")
            == "es"
        )

        # Log out to test if language persists on login. The reload of the
        # profile host page reopened the profile dialog, whose overlay would
        # intercept menu clicks; go to the dashboard first.
        driver.get(self.base_url + "/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "preferences-btn"))
        )
        driver.find_element(By.ID, "preferences-btn").click()
        # The preferences dropdown is a ContentMenu that renders li.content-menu-item elements.
        # The logout option is the last item (profile=0, contacts=1, logout=2).
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "li.content-menu-item[data-index='2']")
            )
        ).click()

        # Wait for login page
        WebDriverWait(self.driver, self.wait_time).until(
            EC.title_is("Login - Fidus Writer")
        )

        # Login again
        driver.find_element(By.ID, "id-login").send_keys("Yeti")
        driver.find_element(By.ID, "id-password").send_keys("otter1")
        driver.find_element(By.ID, "login-submit").click()

        # Wait for dashboard page
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "preferences-btn"))
        )

        # Go to profile page
        self.open_profile_dialog()

        # Check if the language is still Spanish
        self.open_profile_tab("profile-tab-language")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "language"))
        )
        select = driver.find_element(By.ID, "language")
        self.assertEqual(
            select.get_attribute("value"),
            "es",
            "Language should still be set to Spanish after logout/login",
        )

        # Check if the user in the database has the updated language
        user = User.objects.get(username="Yeti")
        self.assertEqual(
            user.language,
            "es",
            "Language should be set to Spanish in database",
        )
