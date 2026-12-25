import os
import shutil
from tempfile import mkdtemp

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.wait import WebDriverWait
from testing.live_server import ChannelsLiveServerTestCase
from testing.selenium_helper import SeleniumHelper


class UserTemplateManagerTest(SeleniumHelper, ChannelsLiveServerTestCase):
    fixtures = ["initial_documenttemplates.json", "initial_styles.json"]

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
        self.user = self.create_user(
            username="Yeti", email="yeti@snowman.com", passtext="otter1"
        )
        self.login_user(self.user, self.driver, self.client)

    def test_template_export_import(self):
        driver = self.driver
        driver.get(f"{self.base_url}/templates/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".fw-contents tbody tr")
            )
        )
        templates = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .fa-file"
        )
        self.assertEqual(len(templates), 1)
        editable_templates = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .fw-data-table-title a"
        )
        self.assertEqual(len(editable_templates), 0)
        self.driver.execute_script(
            "arguments[0].click();",
            self.driver.find_element(
                By.CSS_SELECTOR, ".fw-data-table tbody input.entry-select"
            ),
        )
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: d.find_element(
                By.CSS_SELECTOR, ".fw-data-table tbody input.entry-select"
            ).is_selected()
        )
        # Try to delete the default template - should fail
        self.driver.find_element(By.CSS_SELECTOR, ".dt-bulk-dropdown").click()
        delete_item = WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, 'li.content-menu-item[data-index="0"]')
            )
        )
        delete_item.click()
        alert_element = WebDriverWait(self.driver, self.wait_time).until(
            EC.visibility_of_element_located((By.CLASS_NAME, "alerts-error"))
        )
        self.assertIn(
            "You cannot delete system document templates.",
            alert_element.text,
        )
        self.assertEqual(alert_element.is_displayed(), True)
        # Duplicate default template
        self.driver.find_element(By.CSS_SELECTOR, ".dt-bulk-dropdown").click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, 'li.content-menu-item[data-index="1"]')
            )
        ).click()
        # Wait for the duplicate to appear in the table
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(
                    By.CSS_SELECTOR,
                    ".fw-contents tbody tr .fw-data-table-title a",
                )
            )
            == 1
        )
        editable_templates = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .fw-data-table-title a"
        )
        self.assertEqual(len(editable_templates), 1)
        # Enter copied template and modify title
        editable_templates[0].click()
        title_field = self.driver.find_element(
            By.CSS_SELECTOR, ".title-id input.title"
        )
        title_field.send_keys(" COPY")
        import_id_field = self.driver.find_element(
            By.CSS_SELECTOR, "input.import-id"
        )
        import_id_field.send_keys("-1")
        self.driver.find_element(
            By.CSS_SELECTOR, 'button[data-action-id="save"]'
        ).click()
        alert_element = WebDriverWait(self.driver, self.wait_time).until(
            EC.visibility_of_element_located((By.CLASS_NAME, "alerts-info"))
        )
        self.assertEqual(alert_element.is_displayed(), True)
        self.driver.refresh()
        # Download the file
        self.driver.find_element(
            By.CSS_SELECTOR, 'button[data-action-id="download"]'
        ).click()
        alert_element = WebDriverWait(self.driver, self.wait_time).until(
            EC.visibility_of_element_located((By.CLASS_NAME, "alerts-info"))
        )
        self.assertEqual(alert_element.is_displayed(), True)
        file_path = os.path.join(
            self.download_dir, "copy-of-standard-article-copy.fidustemplate"
        )
        self.wait_until_file_exists(file_path, self.wait_time)
        assert os.path.isfile(file_path)
        self.driver.refresh()
        self.driver.find_element(By.CSS_SELECTOR, "button.close").click()
        upload_button = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (
                    By.XPATH,
                    '//*[normalize-space()="Upload FIDUSTEMPLATE file"]',
                )
            )
        )
        upload_button.click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#fidus-template-uploader"
        ).send_keys(file_path)
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Import"]'
        ).click()
        # Wait for the imported template to appear in the table
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(
                    By.CSS_SELECTOR,
                    ".fw-contents tbody tr .fw-data-table-title a",
                )
            )
            == 2
        )
        editable_templates = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr .fw-data-table-title a"
        )
        self.assertEqual(len(editable_templates), 2)
        os.remove(file_path)
        editable_templates[1].click()
        # Wait for the template editor to finish loading
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(By.CSS_SELECTOR, ".export-templates button")
            )
            == 3
        )
        export_template_buttons = self.driver.find_elements(
            By.CSS_SELECTOR, ".export-templates button"
        )
        self.assertEqual(len(export_template_buttons), 3)
        self.driver.find_element(By.CSS_SELECTOR, "button.close").click()
        # Create file based on copied template
        self.driver.get(self.base_url + "/documents/")
        # Wait for the document overview to fully load (dropdown only appears
        # after template data has been fetched and multipleNewDocumentMenuItem
        # has been called), then open it
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "li.new_document .dropdown")
            )
        ).click()
        # Wait for pulldown items to be rendered, scoped to the new_document
        # menu item to avoid matching items in other open menus
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(
                    By.CSS_SELECTOR, "li.new_document .fw-pulldown-item"
                )
            )
            >= 2
        )
        self.driver.find_elements(
            By.CSS_SELECTOR, "li.new_document .fw-pulldown-item"
        )[1].click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").send_keys(
            "Article"
        )

        def wait_for_new_fidus(before_files):
            WebDriverWait(self.driver, self.wait_time).until(
                lambda _: [
                    f
                    for f in set(os.listdir(self.download_dir)) - before_files
                    if f.endswith(".fidus") and not f.endswith(".crdownload")
                ]
            )
            new_files = sorted(
                f
                for f in set(os.listdir(self.download_dir)) - before_files
                if f.endswith(".fidus") and not f.endswith(".crdownload")
            )
            return os.path.join(self.download_dir, new_files[0])

        # Export full
        before = set(os.listdir(self.download_dir))
        self.driver.find_element(
            By.CSS_SELECTOR, '.header-nav-item[title="File handling"]'
        ).click()
        self.click_menu_item("Download")
        path = wait_for_new_fidus(before)
        fat_file_path = os.path.join(self.download_dir, "fat.fidus")
        os.rename(path, fat_file_path)
        # Export slim
        before = set(os.listdir(self.download_dir))
        self.driver.find_element(
            By.CSS_SELECTOR,
            '.header-nav-item[title="Export of the document contents"]',
        ).click()
        self.click_menu_item("Slim FIDUS")
        path = wait_for_new_fidus(before)
        slim_file_path = os.path.join(self.download_dir, "slim.fidus")
        os.rename(path, slim_file_path)

        def open_import_dialog():
            if not self.driver.current_url.rstrip("/").endswith("/documents"):
                self.driver.get(self.base_url + "/documents/")
            import_btn = WebDriverWait(self.driver, self.wait_time).until(
                EC.element_to_be_clickable(
                    (
                        By.CSS_SELECTOR,
                        "button.fw-text-menu[title^='Import document']",
                    )
                )
            )
            self.driver.execute_script("arguments[0].click();", import_btn)
            WebDriverWait(self.driver, self.wait_time).until(
                EC.visibility_of_element_located(
                    (
                        By.CSS_SELECTOR,
                        '.fw-dialog[aria-describedby="import_document"]',
                    )
                )
            )

        def submit_import_dialog():
            self.click_dialog_button("Import", dialog_id="import_document")
            WebDriverWait(self.driver, self.wait_time).until(
                EC.invisibility_of_element_located(
                    (
                        By.CSS_SELECTOR,
                        '.fw-dialog[aria-describedby="import_document"]',
                    )
                )
            )

        def delete_only_document():
            self.driver.get(self.base_url + "/documents/")
            WebDriverWait(self.driver, self.wait_time).until(
                EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, "tr:nth-child(1) > td > label")
                )
            ).click()
            WebDriverWait(self.driver, self.wait_time).until(
                EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, ".dt-bulk-dropdown")
                )
            ).click()
            self.click_menu_item("Delete selected")
            self.click_dialog_button("Delete")
            WebDriverWait(self.driver, self.wait_time).until(
                lambda d: len(
                    d.find_elements(
                        By.CSS_SELECTOR,
                        ".fw-contents tbody tr a.fw-data-table-title",
                    )
                )
                == 0
            )

        def delete_first_template(expected_remaining):
            WebDriverWait(self.driver, self.wait_time).until(
                lambda d: len(
                    d.find_elements(
                        By.CSS_SELECTOR, ".delete-doc-template .fa-trash-can"
                    )
                )
                > 0
            )
            icon = self.driver.find_elements(
                By.CSS_SELECTOR, ".delete-doc-template .fa-trash-can"
            )[0]
            self.driver.execute_script("arguments[0].click();", icon)
            self.click_dialog_button("Delete")
            WebDriverWait(self.driver, self.wait_time).until(
                lambda d: len(
                    d.find_elements(
                        By.CSS_SELECTOR, ".delete-doc-template .fa-trash-can"
                    )
                )
                == expected_remaining
            )

        # Exit editor
        self.driver.find_element(
            By.CSS_SELECTOR, "#close-document-top i.fa-times"
        ).click()
        # Delete document via checkbox and bulk action
        delete_only_document()
        # Delete templates
        self.driver.get(self.base_url + "/templates/")
        delete_first_template(1)
        delete_first_template(0)
        # Import slim document
        open_import_dialog()
        self.driver.find_element(By.CSS_SELECTOR, "#doc-uploader").send_keys(
            slim_file_path
        )
        submit_import_dialog()
        # Delete document via checkbox and bulk action
        delete_only_document()
        # Check that document template has no export templates
        self.driver.get(self.base_url + "/templates/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".fw-data-table-title a")
            )
        )
        self.driver.find_element(
            By.CSS_SELECTOR, ".fw-data-table-title a"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(By.CSS_SELECTOR, ".export-templates button")
            )
            >= 1
        )
        export_template_buttons = self.driver.find_elements(
            By.CSS_SELECTOR, ".export-templates button"
        )
        self.assertEqual(len(export_template_buttons), 1)
        self.driver.find_element(
            By.CSS_SELECTOR, ".template-editor-page button.close"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".template-editor-page")
            )
        )
        # Delete template
        delete_first_template(0)
        # Import fat file
        open_import_dialog()
        self.driver.find_element(By.CSS_SELECTOR, "#doc-uploader").send_keys(
            fat_file_path
        )
        submit_import_dialog()
        # Import slim file
        open_import_dialog()
        self.driver.find_element(By.CSS_SELECTOR, "#doc-uploader").send_keys(
            slim_file_path
        )
        submit_import_dialog()
        # Wait for both imported documents to appear before checking count
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(
                    By.CSS_SELECTOR,
                    ".fw-contents tbody tr a.fw-data-table-title",
                )
            )
            == 2
        )
        # Check number of documents
        delete_links = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        )
        self.assertEqual(len(delete_links), 2)
        # Check number of templates
        self.driver.get(self.base_url + "/templates/")
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(By.CSS_SELECTOR, ".fw-data-table-title a")
            )
            == 1
        )
        template_links = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-data-table-title a"
        )
        self.assertEqual(len(template_links), 1)
        # Check export templates in template
        template_links[0].click()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: len(
                d.find_elements(By.CSS_SELECTOR, ".export-templates button")
            )
            == 3
        )
        export_template_buttons = self.driver.find_elements(
            By.CSS_SELECTOR, ".export-templates button"
        )
        self.assertEqual(len(export_template_buttons), 3)
        os.remove(slim_file_path)
        os.remove(fat_file_path)
