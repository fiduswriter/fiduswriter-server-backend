import time
from testing.live_server import ChannelsLiveServerTestCase
from document.tests.editor_helper import EditorHelper
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

class EnterTest(EditorHelper, ChannelsLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        dd = cls.get_drivers(1)
        cls.driver = dd["drivers"][0]
        cls.client = dd["clients"][0]
        cls.driver.implicitly_wait(dd["wait_time"])
        cls.wait_time = dd["wait_time"]

    def setUp(self):
        self.base_url = self.live_server_url
        self.user = self.create_user(username="EnterUser", email="e@t.com", passtext="enterpass")
        self.login_user(self.user, self.driver, self.client)
        return super().setUp()

    def test_enter_splits_body(self):
        doc = self.create_new_document(self.user)
        self.load_document_editor(self.driver, doc)
        body = self.driver.find_element(By.CLASS_NAME, "doc-body")
        body.click()
        body.send_keys("And here is the body.")
        time.sleep(1)
        before = self.driver.execute_script(
            "return document.querySelectorAll('.doc-body p').length;"
        )
        body.send_keys(Keys.ENTER)
        time.sleep(1)
        after = self.driver.execute_script(
            "return document.querySelectorAll('.doc-body p').length;"
        )
        txts = self.driver.execute_script(
            "return [...document.querySelectorAll('.doc-body p')].map(p=>p.textContent);"
        )
        self.assertGreater(after, before, f"Enter did not split. before={before} after={after} txts={txts}")
