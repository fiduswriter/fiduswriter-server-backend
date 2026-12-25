import os
import time
import sys

from testing.live_server import ChannelsLiveServerTestCase
from testing.selenium_helper import SeleniumHelper
from testing.mail import get_outbox, empty_outbox
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException

from django.conf import settings
from django.test import override_settings

from allauth.account.models import EmailConfirmationHMAC, EmailAddress

MAIL_STORAGE_NAME = "editor"


@override_settings(MAIL_STORAGE_NAME=MAIL_STORAGE_NAME)
@override_settings(EMAIL_BACKEND="testing.mail.EmailBackend")
class EditorTest(SeleniumHelper, ChannelsLiveServerTestCase):
    fixtures = [
        "initial_documenttemplates.json",
        "initial_styles.json",
    ]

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
        finally:
            super().tearDownClass()

    def click_site_menu_item(self, href):
        """Navigate via the Design 5 site menu drawer.

        Overview pages no longer render a horizontal header menu; the
        navigation items live in the drawer that opens from the site menu
        button in the header.
        """
        self.retry_click(self.driver, (By.CSS_SELECTOR, "#fw-site-menu-btn"))
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, f'.fw-site-menu-drawer a[href="{href}"]')
            )
        ).click()

    def setUp(self):
        self.base_url = self.live_server_url
        self.verificationErrors = []
        self.accept_next_alert = True
        self.user1 = self.create_user(
            username="Yeti", email="yeti@snowman.com", passtext="otter"
        )
        return super().setUp()

    def tearDown(self):
        self.driver.execute_script("window.localStorage.clear()")
        self.driver.execute_script("window.sessionStorage.clear()")
        super().tearDown()
        empty_outbox(MAIL_STORAGE_NAME)
        if "coverage" in sys.modules.keys():
            # Cool down
            time.sleep(self.wait_time / 3)

    def check_document_count(self, expected_count, timeout=10):
        """
        Check if the number of documents matches the expected count.

        Args:
            expected_count (int): The expected number of documents
            timeout (int): Maximum time to wait in seconds

        Returns:
            bool: True if assertion passes, False if it fails
        """

        def document_count_matches(driver):
            documents = driver.find_elements(
                By.CSS_SELECTOR,
                ".fw-contents tbody tr a.fw-data-table-title",
            )
            return len(documents) == expected_count

        try:
            WebDriverWait(self.driver, timeout).until(document_count_matches)
            return True
        except TimeoutException:
            documents = self.driver.find_elements(
                By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
            )
            actual_count = len(documents)
            raise AssertionError(
                f"Expected {expected_count} documents, but found {actual_count}"
            )

    def assert_with_retry(self, func, *args, max_attempts=3, wait_between=1):
        """
        Retry an assertion multiple times before failing.

        Args:
            func: The function to retry
            *args: Arguments to pass to the function
            max_attempts (int): Number of attempts before failing
            wait_between (int): Seconds to wait between attempts
        """
        for attempt in range(max_attempts):
            try:
                func(*args)
                return
            except AssertionError as e:
                if attempt == max_attempts - 1:
                    raise AssertionError(
                        f"Failed after {max_attempts} attempts. Last error: {str(e)}"
                    )
                time.sleep(wait_between)

    def test_crossrefs_and_internal_links(self):
        self.driver.get(self.base_url)
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        self.click_new_document_button(self.driver)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").send_keys(
            "Test"
        )
        # We enable the abstract
        self.driver.find_element(
            By.CSS_SELECTOR, "#header-navigation > div:nth-child(3) > span"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            (
                "#header-navigation > div:nth-child(3) > div "
                "> ul > li:nth-child(1) > span"
            ),
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            (
                "#header-navigation > div:nth-child(3) > div "
                "> ul > li:nth-child(1) > div > ul > li:nth-child(3) > span"
            ),
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        ActionChains(self.driver).send_keys(Keys.LEFT).send_keys(
            "An abstract title"
        ).perform()
        time.sleep(1)
        self.driver.find_element(
            By.CSS_SELECTOR, "#toolbar > div > div > div:nth-child(3) > div"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            (
                "#toolbar > div > div > div:nth-child(3) > div > div > "
                "ul > li:nth-child(4) > span > label"
            ),
        ).click()
        # We type in the body
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "Body"
        )
        # We add a figure
        button = self.driver.find_element(By.XPATH, '//*[@title="Figure"]')
        button.click()

        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "span.math-field")
            )
        )
        self.driver.find_element(
            By.CSS_SELECTOR, "div.figure-category"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.XPATH, '//*[normalize-space()="Photo"]')
            )
        ).click()
        # click on 'Insert image' button
        # The button's click listener is bound only after the MathLive module
        # finishes loading, so retry the click until the image selection
        # dialog opens.
        for _attempt in range(5):
            self.driver.find_element(By.ID, "insert-figure-image").click()
            try:
                WebDriverWait(self.driver, 2).until(
                    EC.presence_of_element_located(
                        (By.XPATH, '//*[normalize-space()="Add new image"]')
                    )
                )
                break
            except TimeoutException:
                continue

        upload_button = self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Add new image"]'
        )

        upload_button.click()

        # image path
        image_path = os.path.join(
            settings.PROJECT_PATH, "document/tests/uploads/image.png"
        )

        # in order to select the image we send the image path in the
        # LOCAL MACHINE to the input tag
        upload_image_url = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, '#editimage input[type="file"]')
            )
        )
        upload_image_url.send_keys(image_path)

        # click on 'Upload' button
        self.driver.find_element(
            By.XPATH,
            '//*[contains(@class, "fw-button") and normalize-space()="Upload"]',
        ).click()

        time.sleep(2)
        db_info = self.driver.execute_script(
            "return {user: Object.keys(window.theApp.imageDB.db).length, doc: Object.keys(window.theApp.page.mod.db.imageDB.db).length}"
        )
        console_logs = self.driver.get_log("browser")
        print(
            "DEBUG image upload: dialogs=",
            len(self.driver.find_elements(By.CSS_SELECTOR, ".fw-dialog")),
            "alerts=",
            [
                a.text
                for a in self.driver.find_elements(
                    By.CSS_SELECTOR, "#fw-alerts-wrapper li"
                )
            ],
            "images=",
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".image-selection-table img"
                )
            ),
            "fa-check=",
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".fw-data-table i.fa-check"
                )
            ),
            "db_info=",
            db_info,
            "console=",
            [
                log.get("message", "")
                for log in console_logs
                if "DEBUG selection" in log.get("message", "")
            ],
        )

        # click on 'Use image' button
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".image-selection-table table tbody tr")
            )
        )

        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, "#fw-alerts-wrapper li.fw-visible")
            )
        )
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Use image"]'
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, "button.fw-dark").click()

        caption = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "div.doc-body figure figcaption")
            )
        )

        caption.click()

        caption.send_keys("Caption")

        ActionChains(self.driver).send_keys(Keys.RIGHT).perform()
        # We add a cross reference for the heading
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#toolbar > div > div > div:nth-child(9) > button > span > i",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#edit-link > div:nth-child(2) > select"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#edit-link > div:nth-child(2) > select > option:nth-child(2)",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-dark"
        ).click()
        cross_reference = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".doc-body .cross-reference")
            )
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, ".doc-body .cross-reference"),
                "An abstract title",
            )
        )
        cross_reference = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body .cross-reference"
        )
        self.assertEqual(cross_reference.text, "An abstract title")
        # We add a second cross reference to the figure
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#toolbar > div > div > div:nth-child(9) > button > span > i",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#edit-link > div:nth-child(2) > select"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#edit-link > div:nth-child(2) > select > option:nth-child(3)",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-dark"
        ).click()
        figure_cross_reference = self.driver.find_elements(
            By.CSS_SELECTOR, ".doc-body .cross-reference"
        )[1]
        assert figure_cross_reference.text == "Photo 1"
        # We add an internal link
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#toolbar > div > div > div:nth-child(9) > button > span > i",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#edit-link > div:nth-child(5) > select"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#edit-link > div:nth-child(5) > select > option:nth-child(2)",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-dark"
        ).click()
        internal_link = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body a"
        )
        assert internal_link.text == "An abstract title"
        # We change the link text.
        heading = self.driver.find_element(By.CSS_SELECTOR, ".doc-abstract h3")
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", heading
        )
        heading.click()
        ActionChains(self.driver).send_keys(Keys.BACKSPACE).send_keys(
            Keys.BACKSPACE
        ).send_keys(Keys.BACKSPACE).send_keys(Keys.BACKSPACE).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).perform()
        internal_link = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body a"
        )
        assert internal_link.text == "An abstract title"
        assert internal_link.get_attribute("title") == "An abstract"
        cross_reference = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body .cross-reference"
        )
        assert cross_reference.text == "An abstract"
        # We add a second photo figure to increase the count
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body figure").click()
        ActionChains(self.driver).send_keys(Keys.LEFT).perform()
        button = self.driver.find_element(By.XPATH, '//*[@title="Figure"]')
        button.click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "span.math-field")
            )
        )
        self.driver.find_element(
            By.CSS_SELECTOR, "div.figure-category"
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Photo"]'
        ).click()

        # click on 'Insert image' button
        self.driver.find_element(By.ID, "insert-figure-image").click()
        # click on 'Use image' button
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, ".datatable-container img")
            )
        ).click()

        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Use image"]'
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, "button.fw-dark").click()
        time.sleep(1)
        figure_cross_reference = self.driver.find_elements(
            By.CSS_SELECTOR, ".doc-body .cross-reference"
        )[1]
        assert figure_cross_reference.text == "Photo 2"

        # We delete the contents from the heading
        heading = self.driver.find_element(By.CSS_SELECTOR, ".doc-abstract h3")
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", heading
        )
        heading.click()
        # Wait for the click's selection to settle, then delete the heading
        # text and the heading node itself so the cross-reference target
        # becomes missing.
        time.sleep(1)
        for _i in range(20):
            ActionChains(self.driver).send_keys(Keys.BACKSPACE).perform()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".doc-body .cross-reference.missing-target")
            )
        )
        cross_reference = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body .cross-reference.missing-target"
        )
        assert cross_reference.text == "MISSING TARGET"
        internal_link = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body a.missing-target"
        )
        assert internal_link.get_attribute("title") == "Missing target"
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".margin-box.fw-warning"
                )
            ),
            2,
        )
        # We add text to the heading again
        ActionChains(self.driver).send_keys("Title").perform()
        cross_reference = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body .cross-reference"
        )
        assert cross_reference.text == "Title"
        internal_link = self.driver.find_element(
            By.CSS_SELECTOR, ".doc-body a"
        )
        assert internal_link.get_attribute("title") == "Title"
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".margin-box.fw-warning"
                )
            ),
            0,
        )
        # We remove the second figure
        self.driver.find_elements(By.CSS_SELECTOR, ".doc-body figure")[
            1
        ].click()
        button = self.driver.find_element(By.XPATH, '//*[@title="Figure"]')
        button.click()
        self.driver.find_element(
            By.XPATH,
            '//*[contains(@class, "fw-button") and normalize-space()="Remove"]',
        ).click()
        time.sleep(1)
        figure_cross_reference = self.driver.find_elements(
            By.CSS_SELECTOR, ".doc-body .cross-reference"
        )[1]
        assert figure_cross_reference.text == "MISSING TARGET"

    def check_body(self, driver, body_text, seconds=False):
        if seconds is False:
            seconds = self.wait_time
        # Contents is child 5.
        current_body_text = driver.execute_script(
            "return window.theApp.page.view.state.doc.child(5).textContent;"
        )
        if seconds < 0:
            assert False, f"Body text incorrect: {current_body_text}"
        elif current_body_text == body_text:
            return True
        else:
            time.sleep(0.1)
            return self.check_body(driver, body_text, seconds - 0.1)

    def test_track_changes(self):
        self.safe_get(self.driver, self.base_url)
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        self.click_new_document_button(self.driver)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").send_keys(
            "A test article with tracked changes"
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "First I type "
        )
        self.driver.find_element(
            By.CSS_SELECTOR, "button[title=Strong]"
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "some"
        )
        self.driver.find_element(
            By.CSS_SELECTOR, "button[title=Strong]"
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            " standard "
        )
        self.driver.find_element(
            By.CSS_SELECTOR, "button[title=Emphasis]"
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "text"
        )
        self.driver.find_element(
            By.CSS_SELECTOR, "button[title=Emphasis]"
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            " here.\nI'll even write a second paragraph."
        )
        # Turn on tracked changes
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(5) > .header-nav-item"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.visibility_of_element_located(
                (
                    By.XPATH,
                    "//span[contains(@class,'fw-pulldown-item')][normalize-space()='Record']",
                )
            )
        ).click()
        # Make changes
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        ActionChains(self.driver).double_click(
            self.driver.find_element(By.CSS_SELECTOR, ".doc-body strong")
        ).perform()
        self.driver.find_element(
            By.CSS_SELECTOR, "button[title=Strong]"
        ).click()
        ActionChains(self.driver).double_click(
            self.driver.find_element(By.CSS_SELECTOR, ".doc-body em")
        ).perform()
        self.driver.find_element(
            By.CSS_SELECTOR, "button[title=Strong]"
        ).click()
        time.sleep(1)
        ActionChains(self.driver).send_keys(Keys.RIGHT).send_keys(
            Keys.RIGHT
        ).send_keys(Keys.RIGHT).send_keys(Keys.RIGHT).send_keys(
            Keys.RIGHT
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.RIGHT
        ).send_keys(
            Keys.RIGHT
        ).send_keys(
            Keys.RIGHT
        ).send_keys(
            "insertion"
        ).send_keys(
            Keys.RIGHT
        ).send_keys(
            Keys.RIGHT
        ).send_keys(
            Keys.RIGHT
        ).send_keys(
            Keys.ENTER
        ).send_keys(
            Keys.UP
        ).perform()
        time.sleep(1)

        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: len(
                driver.find_elements(
                    By.CSS_SELECTOR, ".margin-box.track:not(.hidden)"
                )
            )
            >= 5
        )
        change_tracking_boxes = self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box.track:not(.hidden)"
        )
        self.assertGreaterEqual(len(change_tracking_boxes), 5)

    def _js_click_first_visible(self, selector):
        """Click the first visible element matching selector via JS."""
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: any(
                e.is_displayed()
                for e in d.find_elements(By.CSS_SELECTOR, selector)
            )
        )
        for e in self.driver.find_elements(By.CSS_SELECTOR, selector):
            if e.is_displayed():
                self.driver.execute_script("arguments[0].click();", e)
                return

    def test_share_document(self):
        yeti2_user = self.create_user(
            username="Yeti2", email="yeti2@snowman.com", passtext="otter"
        )
        self.driver.get(self.base_url)
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        self.click_new_document_button(self.driver)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").send_keys(
            "A test article to share"
        )
        # Turn on tracked changes
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(5) > .header-nav-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "li:nth-child(1) > .fw-pulldown-item"
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "With tracked changes\n"
        )

        # Open share dialog
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "li:nth-child(1) > .fw-pulldown-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-add-button"
        ).click()
        self.driver.find_element(By.ID, "new-contact-user-string").click()
        self.driver.find_element(By.ID, "new-contact-user-string").send_keys(
            "yeti2@snowman.com"
        )
        ActionChains(self.driver).send_keys(Keys.TAB).send_keys(
            Keys.RETURN
        ).perform()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: not driver.find_elements(
                By.ID, "new-contact-user-string"
            )
        )
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-add-button"
        ).click()
        self.driver.find_element(By.ID, "new-contact-user-string").click()
        self.driver.find_element(By.ID, "new-contact-user-string").send_keys(
            "yeti3@snowman.com"
        )
        ActionChains(self.driver).send_keys(Keys.TAB).send_keys(
            Keys.RETURN
        ).perform()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: not driver.find_elements(
                By.ID, "new-contact-user-string"
            )
        )
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-add-button"
        ).click()
        self.driver.find_element(By.ID, "new-contact-user-string").click()
        self.driver.find_element(By.ID, "new-contact-user-string").send_keys(
            "yeti4@snowman.com"
        )
        ActionChains(self.driver).send_keys(Keys.TAB).send_keys(
            Keys.RETURN
        ).perform()
        self._js_click_first_visible(".fw-collaborator-tr .fw-ar-right-btn")
        self.click_menu_item("Write")
        self._js_click_first_visible(
            ".fw-ar-row:nth-child(3) .fw-ar-right-btn"
        )
        self.click_menu_item("Write")
        time.sleep(1)
        self.click_dialog_button("Submit")
        outbox = get_outbox(MAIL_STORAGE_NAME)
        # We keep track of the invitation email to open it later.
        user4_invitation_email = outbox[-1].body
        #  Reopen the share dialog and add users 5-7
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "li:nth-child(1) > .fw-pulldown-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-add-button"
        ).click()
        self.driver.find_element(By.ID, "new-contact-user-string").click()
        self.driver.find_element(By.ID, "new-contact-user-string").send_keys(
            "yeti5@snowman.com,yeti6@snowman.com;yeti7@snowman.com"
        )
        ActionChains(self.driver).send_keys(Keys.TAB).send_keys(
            Keys.RETURN
        ).perform()
        # Downgrade the write rights to read rights for user4
        self._js_click_first_visible(
            ".fw-ar-row:nth-child(3) .fw-ar-right-btn"
        )
        self.click_menu_item("Read")
        # Upgrade the read rights to write rights for user7
        self._js_click_first_visible(
            ".fw-ar-row:nth-child(6) .fw-ar-right-btn"
        )
        self.click_menu_item("Write")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    ".fw-ar-row:nth-child(6) i.icon-access-write",
                )
            )
        )
        self.click_dialog_button("Submit")
        outbox = get_outbox(MAIL_STORAGE_NAME)
        # We keep track of the invitation email to open it later.
        last_three_emails = [
            outbox[-3].body,
            outbox[-2].body,
            outbox[-1].body,
        ]
        user5_invitation_email = next(
            (s for s in last_three_emails if "yeti5" in s), None
        )
        user6_invitation_email = next(
            (s for s in last_three_emails if "yeti6" in s), None
        )
        user7_invitation_email = next(
            (s for s in last_three_emails if "yeti7" in s), None
        )
        # We close the editor
        self.driver.find_element(By.ID, "close-document-top").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, "#fw-alerts-wrapper li.fw-visible")
            )
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # Second user logs in, verifies that he has access
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti2")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.XPATH, '//*[normalize-space()="Go to contacts"]')
            )
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".respond-invite").click()
        # Wait for Accept invite button to appear and use JavaScript click to ensure it works
        accept_button = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.XPATH, '//*[normalize-space()="Accept invite"]')
            )
        )
        # Use JavaScript click to bypass any event handler timing issues
        time.sleep(1)
        self.driver.execute_script("arguments[0].click();", accept_button)
        # Wait for the dialog to close completely
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, ".fw-dialog"))
        )
        self.click_site_menu_item("/")
        # Wait for document list page to load
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        documents = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr"
        )
        self.assertEqual(len(documents), 1)
        write_access_rights = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .icon-access-write"
        )
        self.assertEqual(len(write_access_rights), 1)
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        ActionChains(self.driver).send_keys("... in the body").send_keys(
            Keys.ENTER
        ).perform()
        time.sleep(1)
        assert (
            self.driver.find_element(By.CSS_SELECTOR, ".doc-title").text
            == "A test article to share"
        )
        self.check_body(self.driver, "With tracked changes... in the body")
        self.driver.find_element(By.ID, "close-document-top").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # First user logs in again, removes access rights of second user
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        time.sleep(1)
        self.assert_with_retry(self.check_document_count, 1)
        documents = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        )

        documents[0].click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "li:nth-child(1) > .fw-pulldown-item"
        ).click()
        # Revoke the access rights of Yeti2 by unchecking their row
        self._js_click_first_visible(
            f"#collaborator-user-{yeti2_user.id} .fw-ar-name-label"
        )
        self.click_dialog_button("Submit")
        self.driver.find_element(By.ID, "close-document-top").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # Second user logs in again to verify that access rights are gone
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti2")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        time.sleep(1)
        self.assert_with_retry(self.check_document_count, 0)

        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # Third user signs up
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "fw-login-signup"))
        ).click()
        self.driver.find_element(By.ID, "id-username").send_keys("Yeti3")
        self.driver.find_element(By.ID, "id-password1").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "id-password2").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "id-email").send_keys(
            "yeti3@snowman.com"
        )
        # Scroll all the way down in case we are on a small screen
        self.driver.execute_script(
            "window.scrollTo(0, document.body.scrollHeight);"
        )
        self.driver.find_element(By.ID, "signup-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, 'a[href="mailto:yeti3@snowman.com"]')
            )
        )
        email = EmailAddress.objects.filter(email="yeti3@snowman.com").first()
        self.assertIsNotNone(email)
        confirmation_key = EmailConfirmationHMAC(email).key
        self.driver.get(
            f"{self.base_url}/account/confirm-email/{confirmation_key}/"
        )
        self.driver.find_element(By.ID, "terms-check").click()
        self.driver.find_element(By.ID, "test-check").click()
        self.driver.find_element(By.ID, "submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, ".fw-contents h1"), "Thanks for verifying!"
            )
        )
        self.driver.find_element(By.CSS_SELECTOR, 'a[href="/"]').click()
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti3")
        self.driver.find_element(By.ID, "id-password").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.XPATH, '//*[normalize-space()="Go to contacts"]')
            )
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".respond-invite").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Accept invite"]'
        ).click()
        self.click_site_menu_item("/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        documents = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr"
        )
        self.assertEqual(len(documents), 1)
        read_access_rights = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .icon-access-read"
        )
        self.assertEqual(len(read_access_rights), 1)
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "Some extra content that doesn't show"
        )
        assert (
            self.driver.find_element(By.CSS_SELECTOR, ".doc-title").text
            == "A test article to share"
        )
        self.check_body(self.driver, "With tracked changes... in the body")
        # Make a copy of the file
        old_body = self.driver.find_element(By.CSS_SELECTOR, ".doc-body")
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        # Select by exact menu text: the "Create copy as ..." entry
        # (order 3.5) shifted the positional selector away from
        # "Create copy" (order 3).
        self.driver.find_element(
            By.XPATH,
            '//*[contains(@class, "fw-pulldown-item") and normalize-space()="Create copy"]',
        ).click()
        # Check whether user now has write access.
        # Creating a copy involves 2 HTTP round-trips (createDoc + saveDocument)
        # followed by 3 more parallel requests to initialise the new editor
        # (get_ws_base, get_doc_styles, get_doc_data) before render() replaces
        # document.body and makes old_body stale. Under load this can easily
        # exceed the default wait_time, so give it extra headroom.
        WebDriverWait(self.driver, self.wait_time * 3).until(
            EC.staleness_of(old_body)
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "Some extra content that does show"
        )
        self.check_body(
            self.driver,
            (
                "With tracked changes... in the body"
                "Some extra content that does show"
            ),
        )
        # Filter tracks by users
        change_tracking_boxes = self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box.track:not(.hidden)"
        )
        self.assertEqual(len(change_tracking_boxes), 5)
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#margin-box-filter-track .fw-marginbox-filter-trigger",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#margin-box-filter-track .show-marginbox-options-submenu",
        ).click()
        self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box-filter-track-author"
        )[1].click()
        change_tracking_boxes = self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box.track:not(.hidden)"
        )
        self.assertEqual(len(change_tracking_boxes), 2)
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#margin-box-filter-track .fw-marginbox-filter-trigger",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#margin-box-filter-track .show-marginbox-options-submenu",
        ).click()
        self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box-filter-track-author"
        )[2].click()
        change_tracking_boxes = self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box.track:not(.hidden)"
        )
        self.assertEqual(len(change_tracking_boxes), 2)
        track_filter_btn = self.driver.find_element(
            By.CSS_SELECTOR, "#margin-box-filter-track"
        )
        self.driver.execute_script("arguments[0].click();", track_filter_btn)
        change_tracking_boxes = self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box.track:not(.hidden)"
        )
        self.assertEqual(len(change_tracking_boxes), 0)
        # Give user 1 write access to document
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "li:nth-child(1) > .fw-pulldown-item"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "#share-contact .fw-ar-row:nth-child(1) .fw-ar-name-label",
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (
                    By.CSS_SELECTOR,
                    ".fw-collaborator-tr .fw-ar-right-btn",
                )
            )
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Write"]'
        ).click()
        time.sleep(1)
        self.click_dialog_button("Submit")
        # Tag user 1 in comment
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        ActionChains(self.driver).key_down(Keys.SHIFT).send_keys(
            Keys.LEFT
        ).send_keys(Keys.LEFT).send_keys(Keys.LEFT).send_keys(
            Keys.LEFT
        ).key_up(
            Keys.SHIFT
        ).perform()
        self.driver.find_element(By.CSS_SELECTOR, "button .fa-comment").click()
        ActionChains(self.driver).send_keys("Hello @Yeti").perform()
        tag_user = WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, ".tag-user"))
        )
        self.driver.execute_script("arguments[0].click();", tag_user)
        outbox = get_outbox(MAIL_STORAGE_NAME)
        emails_sent_before_comment = len(outbox)
        self.driver.find_element(
            By.CSS_SELECTOR, ".comment-btns .submit"
        ).click()
        outbox = get_outbox(MAIL_STORAGE_NAME)
        self.assertEqual(emails_sent_before_comment + 1, len(outbox))
        self.driver.find_element(By.ID, "close-document-top").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, 'a[href="/account/sign-up/"]')
            )
        )
        # User 4 signs up using invitation link but different email than what
        # was in the invitation email (this should work)
        invitation_link = self.find_urls(user4_invitation_email)[0]
        self.driver.get(invitation_link)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "fw-login-signup"))
        ).click()
        self.driver.find_element(By.ID, "id-username").send_keys("Yeti4")
        self.driver.find_element(By.ID, "id-password1").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "id-password2").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "id-email").send_keys(
            "yeti4a@snowman.com"
        )
        signup_button = self.driver.find_element(By.ID, "signup-submit")
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", signup_button
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "signup-submit"))
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, 'a[href="mailto:yeti4a@snowman.com"]')
            )
        )
        outbox = get_outbox(MAIL_STORAGE_NAME)
        confirmation_link = self.find_urls(outbox[-1].body)[0]
        self.driver.get(confirmation_link)
        self.driver.find_element(By.ID, "terms-check").click()
        self.driver.find_element(By.ID, "test-check").click()
        self.driver.find_element(By.ID, "submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, ".fw-contents h1"), "Thanks for verifying!"
            )
        )
        self.driver.find_element(By.CSS_SELECTOR, 'a[href="/"]').click()
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti4")
        self.driver.find_element(By.ID, "id-password").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.XPATH, '//*[normalize-space()="Go to contacts"]')
            )
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".respond-invite").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Accept invite"]'
        ).click()
        self.click_site_menu_item("/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 1)
        self.driver.find_element(By.CSS_SELECTOR, "#preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # User 5 signs up with a different email first and then clicks the
        # invitation link and accepts the invite.
        self.create_user(
            username="Yeti5",
            email="yeti5a@snowman.com",
            passtext="TestPassword123!",
        )
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti5")
        self.driver.find_element(By.ID, "id-password").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 0)
        invitation_link = self.find_urls(user5_invitation_email)[0]
        self.driver.get(invitation_link)
        self.driver.find_element(By.CSS_SELECTOR, ".respond-invite").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Accept invite"]'
        ).click()
        self.click_site_menu_item("/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 1)
        self.driver.find_element(By.CSS_SELECTOR, "#preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # User 6 signs up with a different email first and then clicks the
        # invitation link and declines the invite.
        self.create_user(
            username="Yeti6",
            email="yeti6a@snowman.com",
            passtext="TestPassword123!",
        )
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti6")
        self.driver.find_element(By.ID, "id-password").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 0)
        invitation_link = self.find_urls(user6_invitation_email)[0]
        self.driver.get(invitation_link)
        self.driver.find_element(By.CSS_SELECTOR, ".respond-invite").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Decline invite"]'
        ).click()
        self.click_site_menu_item("/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 0)
        self.driver.find_element(By.CSS_SELECTOR, "#preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # User3 signs in and accepts the invite of user7. Access rights
        # should be upgraded to write access.
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti3")
        self.driver.find_element(By.ID, "id-password").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "login-submit").click()
        time.sleep(1)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 2)
        read_access_rights = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .icon-access-read"
        )
        self.assertEqual(len(read_access_rights), 1)
        invitation_link = self.find_urls(user7_invitation_email)[0]
        self.driver.get(invitation_link)
        time.sleep(1)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".respond-invite")
            )
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Accept invite"]'
        ).click()
        self.driver.get(self.base_url + "/documents/")
        time.sleep(1)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 2)
        time.sleep(1)
        doc_texts = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-searchable"
        )
        self.assertEqual(doc_texts[0].text, "A test article to share")
        self.assertEqual(doc_texts[1].text, "Yeti")
        self.assertEqual(doc_texts[2].text, "Copy of A test article to share")
        self.assertEqual(doc_texts[3].text, "Yeti3")
        write_access_rights = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .icon-access-write"
        )
        self.assertEqual(len(write_access_rights), 1)
        document_settings = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .document-settings"
        )
        self.assertEqual(len(document_settings), 1)
        self.driver.find_element(By.CSS_SELECTOR, "#preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # Log in as document owner and downgrade access right of user 3.
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        time.sleep(1)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 2)
        doc_settings_btn = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".fw-contents tbody tr .document-settings")
            )
        )
        self.driver.execute_script("arguments[0].click();", doc_settings_btn)
        # Downgrade the write rights to read rights for user 3
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: any(
                b.is_displayed()
                for b in d.find_elements(By.CSS_SELECTOR, ".fw-ar-right-btn")
            )
        )
        right_buttons = [
            b
            for b in self.driver.find_elements(
                By.CSS_SELECTOR, ".fw-ar-right-btn"
            )
            if b.is_displayed()
        ]
        right_buttons[0].click()
        self.click_menu_item("Read")
        self.click_dialog_button("Submit")
        # Wait for the settings dialog and any menu overlay to disappear
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, ".fw-dialog"))
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".fw-overlay")
            )
        )
        # Enter contacts page and check number of contacts
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        ).click()
        self.retry_click(
            self.driver,
            (
                By.XPATH,
                '//li[contains(@class, "fw-content-menu-item")][contains(normalize-space(.), "Contacts")]',
            ),
        )
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".contacts-table .entry-select.user"
                )
            ),
            4,
        )
        # Delete contact connection of user 4 - doc access should be gone.
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                [
                    x
                    for x in d.find_elements(
                        By.CSS_SELECTOR, ".delete-single-contact"
                    )
                    if x.is_displayed()
                ]
            )
            >= 3
        )
        [
            x
            for x in self.driver.find_elements(
                By.CSS_SELECTOR, ".delete-single-contact"
            )
            if x.is_displayed()
        ][2].click()
        self.click_dialog_button("Delete")
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(
                    By.CSS_SELECTOR, ".contacts-table .entry-select.user"
                )
            )
            == 3
        )
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".contacts-table .entry-select.user"
                )
            ),
            3,
        )
        self.driver.find_element(By.CSS_SELECTOR, "#preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti3")
        self.driver.find_element(By.ID, "id-password").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        self.assert_with_retry(self.check_document_count, 2)
        read_access_rights = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .icon-access-read"
        )
        self.assertEqual(len(read_access_rights), 1)
        self.driver.find_element(By.CSS_SELECTOR, "#preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti4")
        self.driver.find_element(By.ID, "id-password").send_keys(
            "TestPassword123!"
        )
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, ".new_document button")
            )
        )
        # Wait for document list to be interactive
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ".fw-contents"))
        )
        self.assert_with_retry(self.check_document_count, 0)
        self.driver.find_element(By.CSS_SELECTOR, "#preferences-btn").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
