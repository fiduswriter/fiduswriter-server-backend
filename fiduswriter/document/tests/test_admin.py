import time
import os
import shutil
import sys
from tempfile import mkdtemp

from django.conf import settings
from django.test import override_settings
from testing.live_server import ChannelsLiveServerTestCase
from testing.selenium_helper import SeleniumHelper
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support.ui import Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains


@override_settings(E2EE_MODE="disabled")
class AdminTest(SeleniumHelper, ChannelsLiveServerTestCase):
    fixtures = [
        "initial_documenttemplates.json",
        "initial_styles.json",
    ]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.download_dir = mkdtemp()
        driver_data = cls.get_drivers(1, cls.download_dir)
        cls.driver = driver_data["drivers"][0]
        cls.client = driver_data["clients"][0]
        cls.driver.implicitly_wait(driver_data["wait_time"])
        cls.wait_time = driver_data["wait_time"]

    @classmethod
    def tearDownClass(cls):
        try:
            cls.driver.quit()
            shutil.rmtree(cls.download_dir, ignore_errors=True)
        finally:
            super().tearDownClass()

    def setUp(self):
        self.base_url = self.live_server_url
        self.base_admin_url = f"{self.base_url}/admin/"
        self.verificationErrors = []
        self.accept_next_alert = True
        self.admin = self.create_user(
            username="Admin", email="admin@admin.com", passtext="password"
        )
        self.admin.is_superuser = True
        self.admin.is_staff = True
        self.admin.save()
        self.user1 = self.create_user(
            username="User1", email="user1@user.com", passtext="password"
        )
        self.user2 = self.create_user(
            username="User2", email="user2@user.com", passtext="password"
        )
        return super().setUp()

    def tearDown(self):
        self.driver.execute_script("window.localStorage.clear()")
        self.driver.execute_script("window.sessionStorage.clear()")
        super().tearDown()
        if "coverage" in sys.modules.keys():
            # Cool down
            time.sleep(self.wait_time / 3)

    def test_maintenance(self):
        self.driver.get(self.base_admin_url)
        username = self.driver.find_element(By.ID, "id_username")
        username.send_keys("Admin")
        self.driver.find_element(By.ID, "id_password").send_keys("password")
        self.driver.find_element(By.CSS_SELECTOR, "input[type=submit]").click()
        time.sleep(2)
        self.driver.find_element(
            By.CSS_SELECTOR, "a[href='/admin/document/document/maintenance/']"
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, "#update").click()
        # The update button is disabled while the maintenance update runs.
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "#update[disabled]")
            )
        )

    def test_templates(self):
        self.driver.get(self.base_admin_url)
        username = self.driver.find_element(By.ID, "id_username")
        username.send_keys("Admin")
        self.driver.find_element(By.ID, "id_password").send_keys("password")
        self.driver.find_element(By.CSS_SELECTOR, "input[type=submit]").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (
                    By.CSS_SELECTOR,
                    "a[href='/admin/document/documenttemplate/']",
                )
            )
        ).click()
        template_links = self.driver.find_elements(
            By.CSS_SELECTOR, "#result_list tbody a"
        )
        self.assertEqual(1, len(template_links))
        self.driver.find_element(
            By.CSS_SELECTOR, "input[type=checkbox].action-select"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "select[name=action]"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "option[value=duplicate]"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "button.button[type=submit]"
        ).click()
        template_links = WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: (
                links
                if len(
                    links := driver.find_elements(
                        By.CSS_SELECTOR, "#result_list tbody a"
                    )
                )
                == 2
                else False
            )
        )
        self.assertEqual(2, len(template_links))
        self.driver.find_element(By.CSS_SELECTOR, ".field-title a").click()
        self.driver.find_element(By.CSS_SELECTOR, "input.title").click()
        ActionChains(self.driver).send_keys(Keys.BACKSPACE).send_keys(
            Keys.BACKSPACE
        ).send_keys(Keys.BACKSPACE).send_keys(Keys.BACKSPACE).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            "Special Article"
        ).perform()
        self.driver.find_element(By.CSS_SELECTOR, "input.import-id").click()
        ActionChains(self.driver).send_keys(Keys.BACKSPACE).send_keys(
            Keys.BACKSPACE
        ).send_keys(Keys.BACKSPACE).send_keys(Keys.BACKSPACE).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            "special-article"
        ).perform()
        # Open the "Document structure" tab so the part cards are rendered.
        self.driver.find_element(
            By.XPATH,
            '//*[@role="tab"][normalize-space()="Document structure"]',
        ).click()
        time.sleep(1)
        # Open the "Configure" panel of the body richtext card. Cards are
        # found by the id they carry rather than by position so the test does
        # not depend on the card order in the (card-based) structure editor.
        body_card = self.driver.execute_script(
            """
            const inp = Array.from(document.querySelectorAll('input.id'))
                .find(i => i.value === 'body' || i.getAttribute('value') === 'body');
            return inp ? inp.closest('.doc-part-block') : null;
        """
        )
        self.assertIsNotNone(body_card)
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", body_card
        )
        time.sleep(0.5)
        # Reveal the Configure panel (equivalent to using the card's ellipsis
        # menu, but avoids depending on menu positioning in the test).
        self.driver.execute_script(
            "arguments[0].querySelectorAll('.attrs')"
            ".forEach(a => a.classList.remove('hidden'));",
            body_card,
        )
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: any(
                el.is_displayed()
                for el in body_card.find_elements(
                    By.CSS_SELECTOR, ".attrs .initial .ProseMirror"
                )
            )
        )
        initial_para = next(
            el
            for el in body_card.find_elements(
                By.CSS_SELECTOR, ".attrs .initial .ProseMirror"
            )
            if el.is_displayed()
        )
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", initial_para
        )
        time.sleep(0.5)
        initial_para.click()
        ActionChains(self.driver).send_keys("Initial body").perform()
        instructions_para = next(
            el
            for el in body_card.find_elements(
                By.CSS_SELECTOR, ".attrs .instructions .ProseMirror"
            )
            if el.is_displayed()
        )
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});",
            instructions_para,
        )
        time.sleep(0.5)
        instructions_para.click()
        ActionChains(self.driver).send_keys("Body instructions").perform()
        from selenium.webdriver.support.ui import Select as _Select

        _Select(self.driver.find_element(By.ID, "id_user")).select_by_index(2)
        # Modify a document style (lives on the Settings/value tab)
        self.driver.find_element(
            By.XPATH, '//*[@role="tab"][normalize-space()="Settings/value"]'
        ).click()
        time.sleep(1)
        document_style_elements = self.driver.find_elements(
            By.CSS_SELECTOR, ".document-style"
        )
        old_len_document_styles = len(document_style_elements)
        document_style_element = WebDriverWait(
            self.driver, self.wait_time
        ).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, '.document-style[data-id="0"]')
            )
        )
        self.driver.execute_script(
            "arguments[0].scrollIntoView(true);", document_style_element
        )
        time.sleep(0.5)
        self.driver.find_element(
            By.CSS_SELECTOR, '.document-style[data-id="0"]'
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=document-style-dialog] input.slug",
        ).send_keys("fish")
        # The dialog requires a title and CSS contents in addition to the slug.
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=document-style-dialog] input.title",
        ).send_keys("Fish")
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=document-style-dialog] textarea.contents",
        ).send_keys("body { color: red; }")
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=document-style-dialog] button.fw-dark",
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, "[aria-describedby=document-style-dialog]")
            )
        )
        # Delete a document style
        self.driver.execute_script(
            "arguments[0].scrollIntoView(true);",
            self.driver.find_element(By.CSS_SELECTOR, ".document-style"),
        )
        time.sleep(0.5)
        self.driver.find_element(By.CSS_SELECTOR, ".document-style").click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=document-style-dialog] button.fw-orange",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=confirmdeletion] button.fw-dark",
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: len(
                driver.find_elements(By.CSS_SELECTOR, ".document-style")
            )
            == old_len_document_styles
        )
        # Download export template file
        export_template_element = self.driver.find_element(
            By.CSS_SELECTOR, ".export-template"
        )
        self.driver.execute_script(
            "arguments[0].scrollIntoView(true);", export_template_element
        )
        time.sleep(0.5)
        export_template_element.click()
        export_template_link = self.driver.find_element(
            By.CSS_SELECTOR, ".export-template-file a"
        )
        et_file = export_template_link.get_attribute("href").split("/")[-1]
        export_template_link.click()
        self.wait_until_file_exists(
            os.path.join(self.download_dir, et_file), self.wait_time
        )
        assert os.path.isfile(os.path.join(self.download_dir, et_file))
        # Delete export template
        old_len_export_templates = len(
            self.driver.find_elements(By.CSS_SELECTOR, ".export-template")
        )
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=export-template-dialog] button.fw-orange",
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR,
            "[aria-describedby=confirmdeletion] button.fw-dark",
        ).click()
        len_export_templates = WebDriverWait(
            self.driver, self.wait_time
        ).until(
            lambda driver: (
                len_export_templates
                if (
                    len_export_templates := len(
                        driver.find_elements(
                            By.CSS_SELECTOR, ".export-template"
                        )
                    )
                )
                == old_len_export_templates - 1
                else False
            )
        )
        self.assertEqual(old_len_export_templates - 1, len_export_templates)
        old_len_export_templates = len_export_templates
        # Upload export template file
        upload_template_element = self.driver.find_element(
            By.CSS_SELECTOR, ".export-template .fa-plus-circle"
        )
        self.driver.execute_script(
            "arguments[0].scrollIntoView(true);", upload_template_element
        )
        time.sleep(0.5)
        upload_template_element.click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    '.fw-dialog[aria-describedby="export-template-dialog"] .fw-media-file-input',
                )
            )
        ).send_keys(os.path.join(self.download_dir, et_file))
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: os.path.basename(et_file)
            in d.find_element(
                By.CSS_SELECTOR,
                '.fw-dialog[aria-describedby="export-template-dialog"] .export-template-file',
            ).text
        )
        self.click_dialog_button("Save", dialog_id="export-template-dialog")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (
                    By.CSS_SELECTOR,
                    '.fw-dialog[aria-describedby="export-template-dialog"]',
                )
            )
        )
        len_export_templates = WebDriverWait(
            self.driver, self.wait_time
        ).until(
            lambda driver: (
                len_export_templates
                if (
                    len_export_templates := len(
                        driver.find_elements(
                            By.CSS_SELECTOR, ".export-template"
                        )
                    )
                )
                == old_len_export_templates + 1
                else False
            )
        )
        self.assertEqual(old_len_export_templates + 1, len_export_templates)
        os.remove(os.path.join(self.download_dir, et_file))
        submit_button = self.driver.find_element(
            By.CSS_SELECTOR, "input[type=submit]"
        )
        self.driver.execute_script(
            "arguments[0].scrollIntoView(true);", submit_button
        )
        time.sleep(0.5)
        submit_button.click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, "td.field-user"), "User1"
            )
        )
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, "td.field-user").text,
            "User1",
        )
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, "th.field-title").text,
            "Special Article",
        )
        # Clear the admin session and navigate to the Fidus Writer app.
        # (In Django 5.x the admin "Log out" became a <button type="submit">
        # which collides with the action "Go" button, so we clear the
        # session cookie directly instead.)
        self.driver.delete_cookie(settings.SESSION_COOKIE_NAME)
        self.driver.get(self.base_url)
        # Wait for the SPA login form to render before typing
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "id-login"))
        )
        # Logging in as User 1
        self.driver.find_element(By.ID, "id-login").send_keys("User1")
        self.driver.find_element(By.ID, "id-password").send_keys("password")
        self.driver.find_element(By.ID, "login-submit").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "#new_document-button")
            )
        )
        self.driver.execute_script(
            "document.querySelector('#new_document-button').click()"
        )
        item = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    "#fw-overview-menu > li.new_document .fw-pulldown li:nth-child(2) .fw-pulldown-item",
                )
            )
        )
        self.driver.execute_script("arguments[0].click();", item)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, ".doc-body"), "Initial body"
            )
        )
        body_text = self.driver.find_element(By.CSS_SELECTOR, ".doc-body").text
        self.assertEqual(body_text, "Initial body")
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, ".margin-box.help").text,
            "Body instructions",
        )
        # Open share dialog
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        self.driver.find_element(
            By.XPATH,
            '//*[contains(@class, "fw-pulldown-item") and normalize-space()="Share"]',
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-dialog .fw-add-button"
        ).click()
        self.driver.find_element(By.ID, "new-contact-user-string").click()
        ActionChains(self.driver).send_keys("user2@user.com").send_keys(
            Keys.TAB
        ).send_keys(Keys.RETURN).perform()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, ".fw-collaborator-tr .edit-right")
            )
        ).click()
        self.driver.find_element(
            By.XPATH,
            '//*[contains(@class, "fw-content-menu-item")][normalize-space()="Write"]',
        ).click()
        self.click_dialog_button("Submit")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, ".fw-dialog"))
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "close-document-top"))
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Log out"]'
        ).click()
        # Login as User2
        self.driver.find_element(By.ID, "id-login").send_keys("User2")
        self.driver.find_element(By.ID, "id-password").send_keys("password")
        self.driver.find_element(By.ID, "login-submit").click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Go to contacts"]'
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
        # Navigate back to the documents overview.
        self.driver.get(f"{self.base_url}/documents/")
        doc_link = WebDriverWait(self.driver, self.wait_time * 2).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    ".fw-contents tbody tr a.fw-data-table-title",
                )
            )
        )
        self.driver.execute_script("arguments[0].click();", doc_link)
        body_text = (
            WebDriverWait(self.driver, self.wait_time)
            .until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".doc-body")))
            .text
        )
        self.assertEqual(body_text, "Initial body")
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, ".margin-box.help").text,
            "Body instructions",
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body p").click()
        ActionChains(self.driver).send_keys(Keys.END).send_keys(
            Keys.BACKSPACE
        ).send_keys(Keys.BACKSPACE).send_keys(Keys.BACKSPACE).send_keys(
            Keys.BACKSPACE
        ).send_keys(
            "text"
        ).perform()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, ".doc-body"), "Initial text"
            )
        )
        # Create regular copy
        old_body = self.driver.find_element(By.CSS_SELECTOR, ".doc-body")
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        self.click_menu_item("Create copy")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.staleness_of(old_body)
        )
        # The copied document's editor renders asynchronously (webfonts +
        # document load); wait for the fonts so the layout settles before
        # checking the body text.
        self.driver.set_script_timeout(30)
        self.driver.execute_async_script(
            "document.fonts.ready.then(() => "
            "arguments[arguments.length - 1]())"
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, ".doc-body"), "Initial text"
            )
        )
        body_text = self.driver.find_element(By.CSS_SELECTOR, ".doc-body").text
        self.assertEqual(body_text, "Initial text")
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, ".margin-box.help").text,
            "Body instructions",
        )
        # Create copy with different template
        old_body = self.driver.find_element(By.CSS_SELECTOR, ".doc-body")
        self.driver.find_element(
            By.CSS_SELECTOR, ".header-menu:nth-child(1) > .header-nav-item"
        ).click()
        self.click_menu_item("Create copy as ...")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".fw-dialog select.fw-button")
            )
        )
        _Select(
            self.driver.find_element(
                By.CSS_SELECTOR, ".fw-dialog select.fw-button"
            )
        ).select_by_value("standard-article")
        self.click_dialog_button("Copy")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.staleness_of(old_body)
        )
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, ".doc-body"), "Initial text"
            )
        )
        body_text = self.driver.find_element(By.CSS_SELECTOR, ".doc-body").text
        # The text should still be the same, but there should be no
        # instruction boxes in this template.
        self.assertEqual(body_text, "Initial text")
        instruction_boxes = self.driver.find_elements(
            By.CSS_SELECTOR, ".margin-box.help:not(.hidden)"
        )
        self.assertEqual(0, len(instruction_boxes))

    def test_template_export_import(self):
        self.driver.get(self.base_admin_url)
        username = self.driver.find_element(By.ID, "id_username")
        username.send_keys("Admin")
        self.driver.find_element(By.ID, "id_password").send_keys("password")
        self.driver.find_element(By.CSS_SELECTOR, "input[type=submit]").click()
        time.sleep(2)
        self.driver.find_element(
            By.CSS_SELECTOR, "a[href='/admin/document/documenttemplate/']"
        ).click()
        # Download template
        template_links = self.driver.find_elements(
            By.CSS_SELECTOR, "#result_list tbody a"
        )
        self.assertEqual(1, len(template_links))
        self.driver.find_element(
            By.CSS_SELECTOR, "input[type=checkbox].action-select"
        ).click()
        Select(
            self.driver.find_element(By.CSS_SELECTOR, 'select[name="action"]')
        ).select_by_value("download")
        self.driver.find_element(
            By.CSS_SELECTOR, "button[type=submit], input[type=submit]"
        ).click()
        path = os.path.join(
            self.download_dir, "standard-article.fidustemplate"
        )
        self.wait_until_file_exists(path, self.wait_time)
        assert os.path.isfile(path)

        # Disable file dialog
        self.driver.execute_script(
            "HTMLInputElement.prototype.click = function() {"
            "if(this.type !== 'file') {HTMLElement.prototype.click.call(this)}"
            "}"
        )
        # Upload template again
        self.driver.find_element(By.CSS_SELECTOR, "#upload-template").click()
        time.sleep(1)
        self.driver.find_element(
            By.CSS_SELECTOR, "#fidus-template-uploader"
        ).send_keys(path)
        # The import runs asynchronously and the page reloads when it is done;
        # wait until the second template appears.
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: len(
                driver.find_elements(By.CSS_SELECTOR, "#result_list tbody a")
            )
            == 2
        )
        template_links = self.driver.find_elements(
            By.CSS_SELECTOR, "#result_list tbody a"
        )
        self.assertEqual(2, len(template_links))
        # Delete file
        os.remove(path)
