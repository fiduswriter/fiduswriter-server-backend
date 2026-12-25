import time
from urllib.parse import urlparse

from testing.live_server import ChannelsLiveServerTestCase
from testing.selenium_helper import SeleniumHelper
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


class PathTest(SeleniumHelper, ChannelsLiveServerTestCase):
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

    def setUp(self):
        self.base_url = self.live_server_url
        self.verificationErrors = []
        self.accept_next_alert = True
        self.user1 = self.create_user(
            username="Yeti", email="yeti@snowman.com", passtext="otter"
        )

    def test_move_document(self):
        self.driver.get(self.base_url)
        self.driver.find_element(By.ID, "id-login").send_keys("Yeti")
        self.driver.find_element(By.ID, "id-password").send_keys("otter")
        self.driver.find_element(By.ID, "login-submit").click()
        # Enter editor
        self.click_new_document_button(self.driver)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").send_keys(
            "Test"
        )
        time.sleep(1)
        # Design 5: the headerbar shows the document name in
        # #document-heading and the folder in #document-path.
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, "#document-heading"
            ).text,
            "Test",
        )
        self.driver.find_element(By.CSS_SELECTOR, "#document-path").click()
        self.driver.find_element(By.CSS_SELECTOR, "#document-path").click()
        self.driver.find_element(By.CSS_SELECTOR, "#document-path").send_keys(
            Keys.CONTROL, "a"
        )
        self.driver.find_element(By.CSS_SELECTOR, "#document-path").send_keys(
            "/Reports/2019/"
        )
        # Rename the document to "Report 23" via the header name field,
        # then commit both name and folder (focusout handlers).
        self.driver.find_element(By.CSS_SELECTOR, "#document-heading").click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#document-heading"
        ).send_keys(Keys.CONTROL, "a")
        self.driver.find_element(
            By.CSS_SELECTOR, "#document-heading"
        ).send_keys("Report 23")
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        # Exit to overview page
        self.driver.find_element(
            By.CSS_SELECTOR, "#close-document-top"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        )
        self.assertEqual(
            urlparse(self.driver.current_url).path, "/documents/Reports/2019/"
        )
        time.sleep(1)
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, ".fw-contents h1").text,
            "/Reports/2019/",
        )
        # Create new folder 'February' and enter
        self.driver.find_element(
            By.CSS_SELECTOR, 'button[title="Create new folder (Alt-f)"]'
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, "#new-folder-name").click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#new-folder-name"
        ).send_keys("February")
        self.driver.find_element(
            By.XPATH, '//button[normalize-space()="Create folder"]'
        ).click()
        time.sleep(1)
        # Enter editor
        self.click_new_document_button(self.driver)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").send_keys(
            "February Doc"
        )
        time.sleep(1)
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, "#document-path").text,
            "Reports/2019/February",
        )
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, "#document-heading"
            ).text,
            "February Doc",
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").send_keys(
            "February Doc Content"
        )
        # Exit to overview page
        self.driver.find_element(
            By.CSS_SELECTOR, "#close-document-top"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.ID, "preferences-btn"))
        )
        self.assertEqual(
            urlparse(self.driver.current_url).path,
            "/documents/Reports/2019/February/",
        )
        time.sleep(1)
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: len(
                driver.find_elements(
                    By.CSS_SELECTOR,
                    ".fw-contents tbody tr a.fw-data-table-title",
                )
            )
            >= 2
        )
        documents = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        )
        self.assertEqual(len(documents), 2)
        self.assertEqual(documents[0].text, "..")
        self.assertEqual(
            documents[1].find_element(By.CSS_SELECTOR, ".fw-searchable").text,
            "February Doc",
        )
        # Go up one folder
        documents[0].click()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: urlparse(driver.current_url).path
            == "/documents/Reports/2019/"
        )
        # URL updates before the folder's AJAX rows have rendered; wait for
        # the new listing content rather than reading stale rows.
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: [
                el.get_attribute("textContent").strip()
                for el in driver.find_elements(
                    By.CSS_SELECTOR,
                    ".fw-contents tbody tr a.fw-data-table-title",
                )
            ][:3]
            == ["..", "February", "Report 23"]
        )
        # Move initial document via overview page
        self.driver.find_element(
            By.CSS_SELECTOR, "tr:nth-child(3) > td > label"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, ".dt-bulk-dropdown"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Move selected"]'
        ).click()
        time.sleep(1)
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, 'input[placeholder="Insert path"]'
            ).get_attribute("value"),
            "/Reports/2019/Report 23",
        )
        # Design 5: the file selector is a column tree; clicking a folder
        # row navigates into it and updates the target path input.
        february_row = WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (
                    By.CSS_SELECTOR,
                    '.fw-file-selector-row[data-path="/Reports/2019/February/"]',
                )
            )
        )
        february_row.find_element(By.CSS_SELECTOR, ".fw-folder-name")
        february_row.click()
        time.sleep(1)
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, 'input[placeholder="Insert path"]'
            ).get_attribute("value"),
            "/Reports/2019/February/Report 23",
        )
        self.driver.find_element(
            By.XPATH,
            '//button[normalize-space()="Submit"]',
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, "#fw-alerts-outer-wrapper li")
            )
        )
        # Document should be gone as it is moved into the February subfolder
        documents = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        )
        self.assertEqual(len(documents), 2)
        self.assertEqual(documents[0].text, "..")
        self.assertEqual(documents[1].text, "February")
        # We enter the February folder. There should be two files now
        documents[1].click()
        time.sleep(1)
        documents = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        )
        self.assertEqual(len(documents), 3)
        self.assertEqual(documents[0].text, "..")
        self.assertEqual(
            documents[1].find_element(By.CSS_SELECTOR, ".fw-searchable").text,
            "Report 23",
        )
        self.assertEqual(
            documents[2].find_element(By.CSS_SELECTOR, ".fw-searchable").text,
            "February Doc",
        )
        # Move both docs to a new folder
        self.driver.find_element(
            By.CSS_SELECTOR, "tr:nth-child(2) > td > label"
        ).click()
        self.driver.find_element(
            By.CSS_SELECTOR, "tr:nth-child(3) > td > label"
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, ".dt-bulk-dropdown"))
        ).click()
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Move selected"]'
        ).click()
        time.sleep(1)
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, 'input[placeholder="Insert path"]'
            ).get_attribute("value"),
            "/Reports/2019/February/",
        )
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="New folder"]'
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, "#new-folder-name").click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#new-folder-name"
        ).send_keys("Documents")
        self.driver.find_element(
            By.XPATH,
            ('//button[normalize-space()="Create folder"]'),
        ).click()
        new_folder_path = self.driver.find_element(
            By.CSS_SELECTOR, 'input[placeholder="Insert path"]'
        ).get_attribute("value")
        self.assertTrue(
            new_folder_path.endswith("/Documents/"),
            f"expected new folder path ending in /Documents/, got {new_folder_path}",
        )
        self.driver.find_element(
            By.XPATH,
            '//button[normalize-space()="Submit"]',
        ).click()

        # Both documents are now in the newly created Documents folder.
        self.driver.get(self.base_url + "/documents" + new_folder_path)
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: len(
                driver.find_elements(
                    By.CSS_SELECTOR,
                    ".fw-contents tbody tr a.fw-data-table-title",
                )
            )
            == 3
        )
        documents = self.driver.find_elements(
            By.CSS_SELECTOR, ".fw-contents tbody tr a.fw-data-table-title"
        )
        self.assertEqual(
            documents[1].find_element(By.CSS_SELECTOR, ".fw-searchable").text,
            "Report 23",
        )
        self.assertEqual(
            documents[2].find_element(By.CSS_SELECTOR, ".fw-searchable").text,
            "February Doc",
        )
