from testing.selenium_helper import BrowserThread
import os
import sys
import time
from random import randrange
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from django.conf import settings
from testing.live_server import ChannelsLiveServerTestCase
from .editor_helper import EditorHelper


class OneUserTwoBrowsersTests(EditorHelper, ChannelsLiveServerTestCase):
    """
    Tests in which collaboration between two browsers with the same user logged
    into both browsers.
    """

    user = None
    TEST_TEXT = "Lorem ipsum dolor sit amet."
    MULTILINE_TEST_TEXT = "Lorem ipsum\ndolor sit amet."
    fixtures = [
        "initial_documenttemplates.json",
        "initial_styles.json",
    ]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        driver_data = cls.get_drivers(2)
        cls.driver = driver_data["drivers"][0]
        cls.driver2 = driver_data["drivers"][1]
        cls.client = driver_data["clients"][0]
        cls.client2 = driver_data["clients"][1]
        cls.wait_time = driver_data["wait_time"]

    @classmethod
    def tearDownClass(cls):
        try:
            cls.driver.quit()
            cls.driver2.quit()
        finally:
            super().tearDownClass()

    def tearDown(self):
        super().tearDown()
        if "coverage" in sys.modules.keys():
            # Cool down
            time.sleep(self.wait_time / 3)

    def setUp(self):
        self.user = self.create_user()
        self.login_user(self.user, self.driver, self.client)
        self.login_user(self.user, self.driver2, self.client2)
        self.doc = self.create_new_document(self.user)
        super().setUp()

    def get_title(self, driver):
        # Title is child 0.
        return driver.execute_script(
            "return window.theApp.page.view.state.doc.firstChild.textContent;"
        )

    def test_typing(self):
        """
        Test typing in collaborative mode with one user using browser windows
        with the user typing separately at small, random intervals.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        title_input = self.driver.find_element(By.CLASS_NAME, "doc-title")
        title_input2 = self.driver2.find_element(By.CLASS_NAME, "doc-title")

        first_part = "Here is "
        second_part = "my title"

        for i in range(8):
            title_input.send_keys(second_part[i])
            time.sleep(randrange(30, 40) / 200.0)
            title_input2.send_keys(first_part[i])
            time.sleep(randrange(30, 40) / 200.0)

        # Wait for the two editors to be synched
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(16, len(self.get_title(self.driver)))

        self.assertEqual(
            self.get_title(self.driver2), self.get_title(self.driver)
        )

        body_input = self.driver.find_element(By.CLASS_NAME, "doc-body")
        body_input2 = self.driver2.find_element(By.CLASS_NAME, "doc-body")
        body_input.click()
        body_input2.click()

        body_input.click()
        body_input2.click()

        for char in self.TEST_TEXT:
            body_input.send_keys(char)
            time.sleep(randrange(30, 40) / 200.0)
            body_input2.send_keys(char)
            time.sleep(randrange(30, 40) / 200.0)

        # Wait for the two editors to be synched
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(
            len(self.TEST_TEXT) * 2, len(self.get_contents(self.driver))
        )

        self.assertEqual(
            self.get_contents(self.driver2), self.get_contents(self.driver)
        )

    def test_threaded_typing(self):
        """
        Test typing in collaborative mode with one user using browser windows
        with the user typing simultaneously in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        title_input = self.driver.find_element(By.CLASS_NAME, "doc-title")
        title_input2 = self.driver2.find_element(By.CLASS_NAME, "doc-title")

        first_part = "Here is "
        second_part = "my title"

        p1 = BrowserThread(
            target=self.input_text, args=(title_input, second_part)
        )
        p2 = BrowserThread(
            target=self.input_text, args=(title_input2, first_part)
        )
        p1.start()
        p2.start()
        p1.join()
        p2.join()

        # Wait for the two editors to be synched
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(16, len(self.get_title(self.driver)))

        self.assertEqual(
            self.get_title(self.driver2), self.get_title(self.driver)
        )

        body_input = self.driver.find_element(By.CLASS_NAME, "doc-body")
        body_input2 = self.driver2.find_element(By.CLASS_NAME, "doc-body")
        body_input.click()
        body_input2.click()

        body_input.click()
        body_input2.click()

        p1 = BrowserThread(
            target=self.input_text, args=(body_input, self.TEST_TEXT)
        )
        p2 = BrowserThread(
            target=self.input_text, args=(body_input2, self.TEST_TEXT)
        )
        p1.start()
        p2.start()
        p1.join()
        p2.join()

        # Wait for the two editors to be synched
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(
            len(self.TEST_TEXT) * 2, len(self.get_contents(self.driver))
        )

        self.assertEqual(
            self.get_contents(self.driver2), self.get_contents(self.driver)
        )

    def make_bold(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Strong"]')
        button.click()

    def get_boldtext(self, driver):
        btext = driver.find_element(
            By.XPATH, '//*[contains(@class, "doc-body")]/p/strong'
        )
        return btext.text

    def test_select_and_bold(self):
        """
        Test typing in collaborative mode with one user typing and
        another user bold some part of the text in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 22
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,29)")

        p2 = BrowserThread(target=self.make_bold, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(5, len(self.get_boldtext(self.driver2)))

        self.assertEqual(
            len(self.get_boldtext(self.driver)),
            len(self.get_boldtext(self.driver2)),
        )

    def make_italic(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Emphasis"]')
        button.click()

    def get_italictext(self, driver):
        itext = driver.find_element(
            By.XPATH, '//*[contains(@class, "doc-body")]/p/em'
        )
        return itext.text

    def test_select_and_italic(self):
        """
        Test typing in collaborative mode with one user typing and
        another user italic some part of the text in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 23
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,29)")

        p2 = BrowserThread(target=self.make_italic, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(5, len(self.get_italictext(self.driver2)))

        self.assertEqual(
            len(self.get_italictext(self.driver)),
            len(self.get_italictext(self.driver2)),
        )

    def make_numberedlist(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Numbered list"]')
        button.click()

    def get_numberedlist(self, driver):
        numberedTags = driver.find_elements(
            By.XPATH, '//*[contains(@class, "doc-body")]//ol//li'
        )
        return numberedTags

    def test_numberedlist(self):
        """
        Test typing in collaborative mode with one user typing and
        another user use numbered list button in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)
        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 23
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text,
            args=(document_input, self.MULTILINE_TEST_TEXT),
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,24)")

        p2 = BrowserThread(target=self.make_numberedlist, args=(self.driver2,))
        p2.start()
        p2.join()

        # Wait for the first processor to write some text and go to next line
        self.wait_for_doc_size(self.driver2, 47)

        self.driver2.execute_script("window.testCaret.setSelection(42,42)")

        p2 = BrowserThread(target=self.make_numberedlist, args=(self.driver2,))
        p2.start()

        p1.join()
        p2.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(
            len(self.get_numberedlist(self.driver)),
            len(self.get_numberedlist(self.driver2)),
        )

        self.assertEqual(2, len(self.get_numberedlist(self.driver2)))

    def make_bulletlist(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Bullet list"]')
        button.click()

    def get_bulletlist(self, driver):
        bulletTags = driver.find_elements(
            By.XPATH, '//*[contains(@class, "doc-body")]//ul//li'
        )
        return bulletTags

    def test_bulletlist(self):
        """
        Test typing in collaborative mode with one user typing and
        another user use bullet list button in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 23
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text,
            args=(document_input, self.MULTILINE_TEST_TEXT),
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,24)")

        p2 = BrowserThread(target=self.make_bulletlist, args=(self.driver2,))
        p2.start()
        p2.join()

        # Wait for the first processor to write enough text and go to next line
        self.wait_for_doc_size(self.driver2, 47)

        self.driver2.execute_script("window.testCaret.setSelection(42,42)")

        p2 = BrowserThread(target=self.make_bulletlist, args=(self.driver2,))
        p2.start()

        p1.join()
        p2.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(2, len(self.get_bulletlist(self.driver2)))

        self.assertEqual(
            len(self.get_bulletlist(self.driver)),
            len(self.get_bulletlist(self.driver2)),
        )

    def make_blockquote(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Blockquote"]')
        button.click()

    def get_blockquote(self, driver):
        blockquoteTags = driver.find_elements(
            By.XPATH, '//*[contains(@class, "doc-body")]/blockquote'
        )
        return blockquoteTags

    def test_blockquote(self):
        """
        Test typing in collaborative mode with one user typing and
        another user use block qoute button in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 22
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 23)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,24)")

        p2 = BrowserThread(target=self.make_blockquote, args=(self.driver2,))
        p2.start()
        p2.join()
        p1.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(1, len(self.get_blockquote(self.driver2)))

        self.assertEqual(
            len(self.get_blockquote(self.driver)),
            len(self.get_blockquote(self.driver2)),
        )

    def addlink(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Link"]')
        button.click()

        # wait to load popup
        linktitle = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "link-title"))
        )
        linktitle.click()
        self.input_text(linktitle, "Test link")

        link = driver.find_element(By.CLASS_NAME, "link")
        self.input_text(link, "example.com")

        driver.find_element(By.CSS_SELECTOR, "button.fw-dark").click()

    def get_link(self, driver):
        atag = driver.find_element(
            By.XPATH, '//*[contains(@class, "doc-body")]/p/a'
        )
        return atag.text

    def test_add_link(self):
        """
        Test typing in collaborative mode with one user typing and
        another user select some part of the text and add link
        in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 23
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,29)")

        p2 = BrowserThread(target=self.addlink, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(5, len(self.get_link(self.driver2)))

        self.assertEqual(
            len(self.get_link(self.driver)), len(self.get_link(self.driver2))
        )

    def make_footnote(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Footnote"]')
        button.click()

        # wait for footnote to be created
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CLASS_NAME, "footnote-container")
            )
        )

        footnote_box = driver.find_element(By.ID, "footnote-box-container")
        footnote_editor = footnote_box.find_element(
            By.CLASS_NAME, "ProseMirror"
        )
        footnote_editor.click()

        self.input_text(footnote_editor, "footnote Text")

    def get_footnote(self, driver):
        atag = driver.find_element(
            By.XPATH, '//*[@id="footnote-box-container"]/div[2]/div[1]/p[1]'
        )
        return atag.text

    def test_footnote(self):
        """
        Test typing in collaborative mode with one user typing and
        another user add a footnote in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 22
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(27,27)")

        p2 = BrowserThread(target=self.make_footnote, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(13, len(self.get_footnote(self.driver2)))

        self.assertEqual(
            len(self.get_footnote(self.driver)),
            len(self.get_footnote(self.driver2)),
        )

    def perform_delete_undo(self, driver):
        actions = ActionChains(driver)
        actions.send_keys(Keys.BACKSPACE)
        actions.perform()

        button = driver.find_element(By.XPATH, '//*[@title="Undo"]')
        button.click()

    def get_undo(self, driver):
        content = driver.find_element(By.CLASS_NAME, "doc-body")
        return (
            content.get_attribute("innerText")
            .rstrip("\ufeff\n")
            .replace("\n", "")
        )

    def test_delete_undo(self):
        """
        Test typing in collaborative mode with one user typing and
        another user delete and undo some part of the text in two different
        threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 22
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "doc-title")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,29)")

        p2 = BrowserThread(
            target=self.perform_delete_undo, args=(self.driver2,)
        )
        p2.start()
        p1.join()
        p2.join()

        # Wait for the two editors to be synched
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(self.TEST_TEXT, self.get_undo(self.driver2))

        self.assertEqual(
            self.get_undo(self.driver), self.get_undo(self.driver2)
        )

    def get_shadow_root(self, driver, element):
        return driver.execute_script("return arguments[0].shadowRoot", element)

    def make_mathequation(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Math"]')
        button.click()
        # wait for load of popup
        insert_button = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "insert-math"))
        )

        # type formula. MathLive's <math-field> custom element can render
        # without layout size until it has content, so wait for presence
        # rather than visibility.
        math_field = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "math-field"))
        )
        # The MathLive virtual keyboard toggle is not reliable in headless
        # testing, so set the LaTeX value directly through the element's
        # property.
        driver.execute_script(
            "arguments[0].value = arguments[1]", math_field, "2x+3=7"
        )
        WebDriverWait(driver, self.wait_time).until(
            lambda d: d.execute_script(
                "return document.querySelector('math-field')?.getValue()"
            )
            == "2x+3=7"
        )
        insert_button.click()

    def get_mathequation(self, driver):
        math = driver.find_element(By.XPATH, '//*[@class="equation"]')

        return math.get_attribute("data-equation")

    def test_mathequation(self):
        """
        Test typing in collaborative mode with one user typing and
        another user insert math equation in middle of the text in two
        different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 23
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 28)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()
        time.sleep(1)

        self.driver2.execute_script("window.testCaret.setSelection(27,27)")

        p2 = BrowserThread(target=self.make_mathequation, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()

        # Wait for the two editors to be synched
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(
            len(self.get_mathequation(self.driver)),
            len(self.get_mathequation(self.driver2)),
        )

        self.assertEqual(6, len(self.get_mathequation(self.driver2)))

    def add_comment(self, driver):
        button = WebDriverWait(driver, self.wait_time).until(
            EC.element_to_be_clickable((By.XPATH, '//*[@title="Comment"]'))
        )
        button.click()

        textArea = WebDriverWait(driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "div#comment-editor .ProseMirror")
            )
        )
        textArea.click()

        self.input_text(textArea, "My comment")

        submit = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    "div#comment-editor button.submit:not(.fw-disabled)",
                )
            )
        )
        driver.execute_script("arguments[0].click();", submit)

    def get_comment(self, driver):
        # Read the displayed comment paragraph rather than the whole
        # wrapper, which can also contain an open answer/edit form.
        comment = driver.find_element(
            By.CSS_SELECTOR, ".comment-text-wrapper .comment-p"
        )
        return comment.text

    def test_comment(self):
        """
        Test typing in collaborative mode with one user typing and
        another user add some comment in middle of the text in two different
        threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 22
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 31)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(24,29)")

        p2 = BrowserThread(target=self.add_comment, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(10, len(self.get_comment(self.driver2)))

        self.assertEqual(
            len(self.get_comment(self.driver)),
            len(self.get_comment(self.driver2)),
        )

        # Change comment
        self.driver.find_element(
            By.CSS_SELECTOR, ".margin-box.comment .show-marginbox-options"
        ).click()
        self.driver.find_element(By.CSS_SELECTOR, ".edit-comment").click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#comment-editor p"
        ).send_keys("MODIFICATION")
        self.click_css_js(".comment-is-major", driver=self.driver)
        self.click_css_js(
            "#comment-editor .submit:not(.fw-disabled)",
            driver=self.driver,
        )
        WebDriverWait(self.driver2, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".margin-box.comment-is-major-bgc")
            )
        )
        self.assertEqual(22, len(self.get_comment(self.driver2)))
        self.assertEqual(
            len(self.get_comment(self.driver)),
            len(self.get_comment(self.driver2)),
        )
        time.sleep(1)
        # Add comment answer
        self.click_css_js(".margin-box.comment", driver=self.driver2)
        answer_input = WebDriverWait(self.driver2, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "#answer-editor .ProseMirror")
            )
        )
        answer_input.send_keys("My answer")
        self.click_css_js(
            ".comment-answer .submit:not(.fw-disabled)",
            driver=self.driver2,
        )
        self.click_css_js(".margin-box.comment", driver=self.driver)
        comment_answer = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".comment-answer .comment-text-wrapper p")
            )
        )
        assert comment_answer.text == "My answer"

        # Modify comment answer
        self.click_css_js(".comment-answer", driver=self.driver)
        self.click_css_js(
            ".comment-answer .show-marginbox-options", driver=self.driver
        )
        self.click_css_js(".edit-comment-answer", driver=self.driver)
        answer_p = WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "#answer-editor p"))
        )
        answer_p.send_keys("\nMODIFICATION")
        self.click_css_js(
            ".comment-answer .submit:not(.fw-disabled)", driver=self.driver
        )
        answer_addition = WebDriverWait(self.driver2, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".comment-answer .comment-text-wrapper p+p")
            )
        )
        assert answer_addition.text == "MODIFICATION"

        # Delete comment answer
        self.click_css_js(".comment-answer", driver=self.driver2)
        self.click_css_js(
            ".comment-answer .show-marginbox-options", driver=self.driver2
        )
        self.click_css_js(".delete-comment-answer", driver=self.driver2)
        WebDriverWait(self.driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".comment-answer.collapse")
            )
        )

        # Delete comment
        self.click_css_js(".margin-box.comment", driver=self.driver)
        self.click_css_js(
            ".margin-box.comment .show-marginbox-options", driver=self.driver
        )
        self.click_css_js(".fw-delete-comment", driver=self.driver)
        WebDriverWait(self.driver2, self.wait_time).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".margin-box.comment")
            )
        )

    def click_top_dialog_button(self, driver, label):
        self.click_dialog_button(label, driver=driver)

    def add_figure(self, driver):
        button = WebDriverWait(driver, self.wait_time).until(
            EC.element_to_be_clickable((By.XPATH, '//*[@title="Figure"]'))
        )
        button.click()

        # #insert-figure-image's click listener is attached asynchronously
        # after MathLive initialization; retry clicking until the image
        # selection dialog actually opens.
        def open_image_selection(d):
            btns = d.find_elements(By.ID, "insert-figure-image")
            if not btns or not btns[0].is_displayed():
                return False
            d.execute_script("arguments[0].click();", btns[0])
            return bool(
                d.find_elements(By.CSS_SELECTOR, ".image-selection-table")
            )

        WebDriverWait(driver, self.wait_time).until(open_image_selection)
        self.click_dialog_button("Add new image", driver=driver)

        # image path
        image_path = os.path.join(
            settings.PROJECT_PATH, "document/tests/uploads/image.png"
        )

        # Send the local image path to the file input scoped to the upload dialog.
        upload_image_url = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    '.fw-dialog[aria-describedby="editimage"] input.fw-media-file-input',
                )
            )
        )
        upload_image_url.send_keys(image_path)

        self.click_dialog_button(
            "Upload", driver=driver, dialog_id="editimage"
        )
        WebDriverWait(driver, self.wait_time).until(
            EC.invisibility_of_element_located(
                (
                    By.CSS_SELECTOR,
                    '.fw-dialog[aria-describedby="editimage"]',
                )
            )
        )
        # Wait for the uploaded image to be preselected before Use image.
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".image-selection-table .fa-check")
            )
        )
        self.click_dialog_button("Use image", driver=driver)
        self.click_dialog_button("Insert", driver=driver)

        caption = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "div.doc-body figure figcaption")
            )
        )
        caption.click()
        # Wait for the figure to be synced to the other browser before
        # typing the caption. Otherwise the caption's typing steps may
        # reach the other editor before its figure node does and the
        # text ends up in the document body instead of the caption.
        other_driver = self.driver2 if driver is self.driver else self.driver
        WebDriverWait(other_driver, self.wait_time).until(
            lambda _: len(self.get_images(other_driver)) > 0
        )
        self.input_text(caption, "My figure")

    def get_images(self, driver):
        images = driver.find_elements(
            By.CSS_SELECTOR, "div.doc-body figure img[data-image]"
        )

        return images

    def get_caption(self, driver):
        caption = driver.find_element(
            By.CSS_SELECTOR, "div.doc-body figure figcaption"
        )

        return caption.text

    def test_insertFigure(self):
        """
        Test typing in collaborative mode with one user typing and
        another user insert figure middle of the text in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        self.add_title(self.driver)

        document_input = self.driver.find_element(By.CLASS_NAME, "ProseMirror")

        # Total: 23
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CLASS_NAME, "ProseMirror")
        content.click()

        self.driver2.execute_script("window.testCaret.setSelection(27,27)")

        p2 = BrowserThread(target=self.add_figure, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()

        # Wait for the two editors to be synched
        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(1, len(self.get_images(self.driver2)))

        self.assertEqual(
            len(self.get_images(self.driver)),
            len(self.get_images(self.driver2)),
        )

        # Wait for captions to be rendered in the DOM before reading
        # their text, as custom node views may recreate the figcaption
        # element briefly during collaborative sync.
        WebDriverWait(self.driver, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, "div.doc-body figure figcaption"),
                "My figure",
            )
        )
        WebDriverWait(self.driver2, self.wait_time).until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, "div.doc-body figure figcaption"),
                "My figure",
            )
        )

        self.assertEqual(9, len(self.get_caption(self.driver2)))
        self.assertEqual(
            len(self.get_caption(self.driver)),
            len(self.get_caption(self.driver2)),
        )

        # Check if image is still there after reload
        self.driver.refresh()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "div.doc-body figure")
            )
        )
        self.assertEqual(1, len(self.get_images(self.driver)))

    def add_citation(self, driver):
        button = driver.find_element(By.XPATH, '//*[@title="Cite"]')
        button.click()

        # click on 'Register new source' button
        register_new_source = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CLASS_NAME, "register-new-bib-source")
            )
        )
        register_new_source.click()

        # select source
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "select-bibtype"))
        )

        # click on article
        Select(
            driver.find_element(By.ID, "select-bibtype")
        ).select_by_visible_text("Article")

        # fill the values
        title_of_publication = driver.find_element(
            By.CSS_SELECTOR, ".field-journaltitle .ProseMirror"
        )
        title_of_publication.click()
        title_of_publication.send_keys("My publication title")

        title = driver.find_element(
            By.CSS_SELECTOR, ".field-title .ProseMirror"
        )
        title.click()
        title.send_keys("My title")

        author_firstName = driver.find_element(
            By.CSS_SELECTOR, ".field-author .given .ProseMirror"
        )
        author_firstName.click()
        time.sleep(1)
        author_firstName.send_keys("John")

        author_lastName = driver.find_element(
            By.CSS_SELECTOR, ".field-author .family .ProseMirror"
        )
        author_lastName.click()
        time.sleep(1)
        author_lastName.send_keys("Doe")

        publication_date = driver.find_element(
            By.CSS_SELECTOR, ".field-date .fw-date"
        )
        publication_date.click()
        time.sleep(1)
        publication_date.send_keys("2012")

        # click on Submit button
        driver.find_element(
            By.XPATH,
            '//*[contains(@class, "fw-button") and normalize-space()="Submit"]',
        ).click()

        # The registered source appears in the "My sources" table. Select
        # it there and move it to the cited-sources column (design 5
        # citation dialog: registering no longer auto-selects the source).
        source_row = WebDriverWait(driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "#my-sources table tbody tr")
            )
        )
        source_row.click()
        driver.find_element(By.CSS_SELECTOR, "#add-cite-source").click()

        # Wait for source to be listed
        WebDriverWait(driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (
                    By.CSS_SELECTOR,
                    "#selected-cite-source-table .selected-source",
                )
            )
        )

        # click on Insert button
        driver.find_element(By.CSS_SELECTOR, ".insert-citation").click()

    def get_citation_within_text(self, driver):
        cite_within_doc = driver.find_element(
            By.CSS_SELECTOR, "div.doc-body span.citation"
        )
        return cite_within_doc.text

    def get_citation_bib(self, driver):
        cite_bib = driver.find_element(By.CLASS_NAME, "doc-bibliography")
        return cite_bib.text

    def test_citation(self):
        """
        Test typing in collaborative mode with one user typing and
        another user adding a citation in two different threads.
        """
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)

        # Set citation style
        self.driver.find_element(
            By.XPATH, '//span[contains(normalize-space(), "Settings")]'
        ).click()
        self.driver.find_element(
            By.XPATH, '//span[normalize-space()="Citation Style"]'
        ).click()
        self.driver.find_element(
            By.XPATH,
            '//span[normalize-space()="APA Style 7th edition"]',
        ).click()
        time.sleep(1)
        # Exit menu by hitting ESC
        self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)

        # Set title
        self.add_title(self.driver)
        document_input = self.driver.find_element(By.CLASS_NAME, "doc-body")

        # Total: 22
        self.driver.execute_script("window.testCaret.setSelection(24,24)")

        p1 = BrowserThread(
            target=self.input_text, args=(document_input, self.TEST_TEXT)
        )
        p1.start()

        # Wait for the first processor to write some text
        self.wait_for_doc_size(self.driver2, 32)

        # Without clicking on content the buttons will not work
        content = self.driver2.find_element(By.CSS_SELECTOR, "div.doc-body p")
        content.click()
        time.sleep(1)

        p2 = BrowserThread(target=self.add_citation, args=(self.driver2,))
        p2.start()
        p1.join()
        p2.join()

        self.wait_for_doc_sync(self.driver, self.driver2)

        # Select citation
        self.driver.find_element(
            By.CSS_SELECTOR, "div.doc-body span.citation"
        ).click()

        # Enter citation dialog
        button = self.driver.find_element(By.XPATH, '//*[@title="Cite"]')
        button.click()

        # Verify that citation is correct in citation dialog. The sources
        # table re-renders while the dialog is open (individual rows are
        # replaced), so read the table body's text through the container
        # instead of holding on to a row element.
        WebDriverWait(self.driver, self.wait_time).until(
            lambda d: "Doe, John"
            in d.execute_script(
                "return document.querySelector("
                "'#my-sources .datatable-container table tbody'"
                ")?.innerText || '';"
            )
        )

        # Close dialog
        cancel_button = self.driver.find_element(
            By.XPATH, '//button[normalize-space()="Cancel"]'
        )
        cancel_button.click()

        # Verify that citation is correct in both documents
        self.assertEqual(
            len(self.get_citation_within_text(self.driver)),
            len(self.get_citation_within_text(self.driver2)),
        )
        self.assertEqual(
            "(Doe, 2012)", self.get_citation_within_text(self.driver2)
        )

        self.assertEqual(
            "Bibliography\nDoe, J. (2012). My title. In My publication title.",
            self.get_citation_bib(self.driver),
        )

        self.assertEqual(
            len(self.get_citation_bib(self.driver)),
            len(self.get_citation_bib(self.driver2)),
        )

        # We delete the citation again: a click on the citation node must
        # give a node selection so the citation dialog opens in edit mode.
        # (A plain caret position would open it in insert mode without a
        # Remove button.)
        def citation_selected(driver):
            node = driver.find_elements(
                By.CSS_SELECTOR, "div.doc-body span.citation"
            )
            if node:
                node[0].click()
            return (
                driver.execute_script(
                    "return window.theApp.page.view.state.selection.node"
                    "?.type?.name || '';"
                )
                == "citation"
            )

        WebDriverWait(self.driver, self.wait_time).until(citation_selected)
        button = self.driver.find_element(By.XPATH, '//*[@title="Cite"]')
        button.click()
        remove_button = WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.XPATH, '//button[normalize-space()="Remove"]')
            )
        )
        remove_button.click()

        self.wait_for_doc_sync(self.driver, self.driver2)

        self.assertEqual(
            len(
                self.driver2.find_elements(
                    By.CSS_SELECTOR, "div.doc-body span.citation"
                )
            ),
            0,
        )

        self.assertEqual(0, len(self.get_citation_bib(self.driver)))

        self.assertEqual(
            len(self.get_citation_bib(self.driver)),
            len(self.get_citation_bib(self.driver2)),
        )

    def test_chat(self):
        "Test whether chat messages can be delivered"
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)
        self.driver.find_element(By.ID, "messageform").click()
        actions = ActionChains(self.driver)
        actions.send_keys("hello\n")
        actions.perform()
        message_body = WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "message-body"))
        )
        assert message_body.text == "hello"

        message_body2 = WebDriverWait(self.driver2, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "message-body"))
        )
        assert message_body2.text == "hello"

    def test_modify_path(self):
        "Test whether changing the path in one editor changes it in the other"
        self.load_document_editor(self.driver, self.doc)
        self.load_document_editor(self.driver2, self.doc)
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").send_keys(
            "Test Article"
        )
        WebDriverWait(self.driver2, self.wait_time).until(
            lambda driver: driver.find_element(
                By.CSS_SELECTOR, "#document-heading"
            ).text
            == "Test Article"
        )
        # Design 5 splits the old path+name field into a folder path field
        # (#document-path) and the document name (#document-heading).
        # Delete existing path and insert just path
        self.driver2.find_element(By.CSS_SELECTOR, "#document-path").click()
        self.driver2.find_element(By.CSS_SELECTOR, "#document-path").send_keys(
            Keys.CONTROL, "a"
        )
        self.driver2.find_element(By.CSS_SELECTOR, "#document-path").send_keys(
            "/Reports/2019/"
        )
        self.driver2.find_element(By.CSS_SELECTOR, ".doc-title").click()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: driver.find_element(
                By.CSS_SELECTOR, "#document-path"
            ).text
            == "Reports/2019"
        )
        # Change the document name in the other editor
        self.driver.find_element(By.CSS_SELECTOR, "#document-heading").click()
        self.driver.find_element(
            By.CSS_SELECTOR, "#document-heading"
        ).send_keys(Keys.CONTROL, "a")
        self.driver.find_element(
            By.CSS_SELECTOR, "#document-heading"
        ).send_keys("Report 23")
        self.driver.find_element(By.CSS_SELECTOR, ".doc-title").click()
        WebDriverWait(self.driver2, self.wait_time).until(
            lambda driver: driver.find_element(
                By.CSS_SELECTOR, "#document-heading"
            ).text
            == "Report 23"
        )
        # Reload page and check if path and name are still the same.
        self.driver.refresh()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "#document-heading")
            )
        )
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, "#document-path").text,
            "Reports/2019",
        )
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, "#document-heading"
            ).text,
            "Report 23",
        )
        # Delete entire path to move the document back to the root folder.
        self.driver2.find_element(By.CSS_SELECTOR, "#document-path").click()
        self.driver2.find_element(By.CSS_SELECTOR, "#document-path").send_keys(
            Keys.CONTROL, "a"
        )
        self.driver2.find_element(By.CSS_SELECTOR, "#document-path").send_keys(
            Keys.DELETE
        )
        self.driver2.find_element(By.CSS_SELECTOR, ".doc-title").click()
        WebDriverWait(self.driver, self.wait_time).until(
            lambda driver: driver.find_element(
                By.CSS_SELECTOR, "#document-path"
            ).text
            == "/"
        )
        self.assertEqual(
            self.driver.find_element(
                By.CSS_SELECTOR, "#document-heading"
            ).text,
            "Report 23",
        )
