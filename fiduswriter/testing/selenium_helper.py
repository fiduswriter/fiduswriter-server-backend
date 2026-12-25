import re
import os
import time
import threading
from urllib3.exceptions import MaxRetryError, ReadTimeoutError
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    ElementNotInteractableException,
    TimeoutException,
    StaleElementReferenceException,
    WebDriverException,
)
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromiumService
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.core.os_manager import ChromeType

from allauth.account.models import EmailAddress
from django.contrib.auth.hashers import make_password
from django.contrib.auth import get_user_model
from django.conf import settings
from django.test import Client
from django.contrib.contenttypes.models import ContentType
import logging

logger = logging.getLogger(__name__)


class SeleniumHelper:
    """
    Methods for manipulating django and the browser for testing purposes.
    """

    login_page = "/"

    def find_urls(self, string):
        return re.findall(
            (
                "http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*(),]|"
                "(?:%[0-9a-fA-F][0-9a-fA-F]))+"
            ),
            string,
        )

    # create django data
    def create_user(
        self, username="User", email="test@example.com", passtext="p4ssw0rd"
    ):
        User = get_user_model()
        user = User.objects.create(
            username=username,
            email=email,
            password=make_password(passtext),
            is_active=True,
        )
        user.save()

        # avoid the unverified-email login trap
        EmailAddress.objects.create(
            user=user, email=email, verified=True, primary=True
        ).save()

        return user

    def close_top_dialog(self, driver=None):
        """Close the topmost visible dialog via its titlebar close button."""
        drv = driver if driver is not None else self.driver

        def find_btn(d):
            dlg = [
                x
                for x in d.find_elements(By.CSS_SELECTOR, ".fw-dialog")
                if x.is_displayed()
            ]
            if not dlg:
                return False
            btn = dlg[-1].find_elements(
                By.CSS_SELECTOR, ".fw-dialog-titlebar-close"
            )
            if btn:
                d.execute_script("arguments[0].click();", btn[-1])
            return bool(btn)

        return WebDriverWait(drv, getattr(self, "wait_time", 20)).until(
            find_btn
        )

    def click_css_js(self, selector, driver=None, timeout=None):
        """Wait for a visible CSS element and click it via JavaScript.

        Useful for controls inside margin boxes or dropdowns that can be
        overlapped by floating bars (e.g. the chat input) or animated panels.
        """
        drv = driver if driver is not None else self.driver
        wait_time = (
            timeout if timeout is not None else getattr(self, "wait_time", 20)
        )
        el = WebDriverWait(drv, wait_time).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, selector))
        )
        drv.execute_script("arguments[0].click();", el)
        return el

    def click_menu_item(self, label, driver=None, timeout=None, exact=True):
        """Click a pulldown/content-menu item matching its text label.

        Uses CSS + JS click so menu position and overlays do not interfere.
        """
        drv = driver if driver is not None else self.driver
        wait_time = (
            timeout if timeout is not None else getattr(self, "wait_time", 20)
        )
        deadline = time.monotonic() + wait_time
        implicit = drv.timeouts.implicit_wait
        drv.implicitly_wait(0.2)
        selectors = (
            '[class~="fw-content-menu-item"], [class~="content-menu-item"], '
            '[class~="fw-pulldown-item"], [role="menuitem"]'
        )
        try:
            while True:
                try:
                    for el in drv.find_elements(By.CSS_SELECTOR, selectors):
                        txt = (el.get_attribute("innerText") or "").strip()
                        match = txt == label if exact else label in txt
                        if (
                            match
                            and el.is_displayed()
                            and "fw-disabled"
                            not in (el.get_attribute("class") or "").split()
                        ):
                            try:
                                el.click()
                            except (
                                ElementClickInterceptedException,
                                ElementNotInteractableException,
                                StaleElementReferenceException,
                            ):
                                drv.execute_script("arguments[0].click();", el)
                            return
                except (
                    StaleElementReferenceException,
                    ElementClickInterceptedException,
                ):
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutException(
                        f"Menu item {label!r} not found in {wait_time}s"
                    )
                time.sleep(0.2)
        finally:
            drv.implicitly_wait(implicit)

    def click_dialog_button(
        self, label, driver=None, timeout=None, dialog_id=None
    ):
        """Click a button by exact label in a dialog.

        Without dialog_id, picks the topmost visible dialog (highest
        z-index). Clicks via JavaScript so overlapping dialogs cannot
        intercept the click, and retries on stale elements while dialogs
        open, close or re-render.
        """
        drv = driver if driver is not None else self.driver
        wait_time = (
            timeout if timeout is not None else getattr(self, "wait_time", 20)
        )
        deadline = time.monotonic() + wait_time
        implicit = drv.timeouts.implicit_wait
        drv.implicitly_wait(0.2)
        dlg_css = (
            f'.fw-dialog[aria-describedby="{dialog_id}"]'
            if dialog_id
            else ".fw-dialog"
        )
        try:
            while True:
                try:
                    dialogs = [
                        d
                        for d in drv.find_elements(By.CSS_SELECTOR, dlg_css)
                        if d.is_displayed()
                    ]
                    if dialogs and not dialog_id:
                        import re as _re

                        def z_index(el):
                            try:
                                m = _re.search(
                                    r"z-index:\s*(\d+)",
                                    el.get_attribute("style") or "",
                                )
                                return int(m.group(1)) if m else 0
                            except Exception:
                                return 0

                        dialogs.sort(key=z_index, reverse=True)
                    for dlg in dialogs:
                        buttons = [
                            b
                            for b in dlg.find_elements(
                                By.CSS_SELECTOR, "button"
                            )
                            if (b.get_attribute("innerText") or "").strip()
                            == label
                            and b.is_displayed()
                            and b.is_enabled()
                        ]
                        if buttons:
                            drv.execute_script(
                                "arguments[0].click();", buttons[0]
                            )
                            return
                except (
                    StaleElementReferenceException,
                    ElementClickInterceptedException,
                ):
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutException(
                        f"Dialog button {label!r} not found in {wait_time}s"
                    )
                time.sleep(0.2)
        finally:
            drv.implicitly_wait(implicit)

    # drive browser
    def login_user(self, user, driver, client):
        client.force_login(user=user)
        cookie = client.cookies[settings.SESSION_COOKIE_NAME]
        # output the cookie to the console for debugging
        logger.debug("cookie: %s" % cookie.value)
        if driver.current_url == "data:,":
            # To set the cookie at the right domain we load the front page.
            driver.get(f"{self.live_server_url}{self.login_page}")
            WebDriverWait(driver, self.wait_time).until(
                EC.presence_of_element_located((By.ID, "id-login"))
            )
        driver.add_cookie(
            {
                "name": settings.SESSION_COOKIE_NAME,
                "value": cookie.value,
                "secure": False,
                "path": "/",
            }
        )

    def login_user_manually(self, user, driver, passtext="p4ssw0rd"):
        username = user.username
        driver.delete_cookie(settings.SESSION_COOKIE_NAME)
        driver.get("{}{}".format(self.live_server_url, "/"))
        driver.find_element(By.ID, "id-login").send_keys(username)
        driver.find_element(By.ID, "id-password").send_keys(passtext)
        driver.find_element(By.ID, "login-submit").click()
        # Wait until there is an element with the ID user-preferences
        # which is only present on the dashboard.
        WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located((By.ID, "user-preferences"))
        )

    def logout_user(self, driver, client):
        client.logout()
        driver.delete_cookie(settings.SESSION_COOKIE_NAME)

    def wait_until_file_exists(self, path, wait_time):
        count = 0
        while not os.path.exists(path):
            time.sleep(1)
            count += 1
            if count > wait_time:
                break

    def retry_click(self, driver, selector, retries=5):
        count = 0
        while count < retries:
            try:
                WebDriverWait(driver, self.wait_time).until(
                    EC.element_to_be_clickable(selector)
                ).click()
                break
            except ElementClickInterceptedException:
                # Alerts may be overlapping the target; wait for them to clear.
                try:
                    WebDriverWait(driver, 6).until(
                        EC.invisibility_of_element_located(
                            (By.CSS_SELECTOR, "#fw-alerts-outer-wrapper li")
                        )
                    )
                except TimeoutException:
                    pass
                count += 1
                time.sleep(1)

    def js_click(self, driver, selector):
        """Click an element via JavaScript once it is present in the DOM.

        Items of deeply nested pulldown menus can open below the fold of the
        fixed-height editor layout, where no scroll container can bring them
        into view: a native click lands outside the viewport and silently
        hits nothing. A JS click dispatches on the element itself and works
        regardless of where the menu renders.

        Menu item selectors often match the wrapping <li> rather than the
        clickable <span class="fw-pulldown-item"> inside it (a native click
        would hit the span, a JS click on the li registers as an outside
        click and closes the menu), so resolve to the item span first.
        """
        element = WebDriverWait(driver, self.wait_time).until(
            EC.presence_of_element_located(selector)
        )
        driver.execute_script(
            "const el = arguments[0];"
            "const item = el.matches('.fw-pulldown-item')"
            " ? el"
            " : el.closest('.fw-pulldown-item')"
            " || el.querySelector('.fw-pulldown-item');"
            "(item || el).click();",
            element,
        )

    def safe_click_element(self, driver, element, retries=3):
        """Click an element, falling back to a JS click if it is not interactable."""
        for attempt in range(retries):
            try:
                element.click()
                return
            except (
                ElementClickInterceptedException,
                ElementNotInteractableException,
            ):
                # Scroll the element to the center of the viewport and retry.
                driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
                    element,
                )
                time.sleep(0.5)
        # Final fallback: click via JavaScript so tests are not blocked by
        # overlapping chrome or elements that Selenium considers not interactable.
        driver.execute_script("arguments[0].click();", element)

    def click_new_document_button(self, driver):
        """Click the new document button and handle the encryption choice dialog if present."""
        from selenium.common.exceptions import StaleElementReferenceException

        for _attempt in range(3):
            try:
                WebDriverWait(driver, self.wait_time).until(
                    EC.element_to_be_clickable(
                        (By.CSS_SELECTOR, ".new_document button")
                    )
                ).click()
                break
            except StaleElementReferenceException:
                time.sleep(0.5)
        try:
            WebDriverWait(driver, 2).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".fw-dialog"))
            )
            driver.find_element(By.CSS_SELECTOR, ".fw-dialog .fw-dark").click()
        except TimeoutException:
            pass

    @classmethod
    def get_drivers(cls, number, download_dir=False, user_agent=False):
        # django native clients, to be used for faster login.
        clients = []
        for i in range(number):
            clients.append(Client())
        drivers = []
        wait_time = 0
        options = webdriver.ChromeOptions()
        options.add_argument("--kiosk-printing")
        options.add_argument("--safebrowsing-disable-download-protection")
        options.add_argument("--safebrowsing-disable-extension-blacklist")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--disable-background-timer-throttling")
        # Disable CSS entry animations (dialogs use an opacity 0 -> 1 fade
        # animation). In headless Chrome the animation clock can stall at
        # opacity 0 between WebDriver commands, which makes Selenium report
        # elements as invisible even though they are rendered on screen.
        options.add_argument("--force-prefers-reduced-motion")
        options.add_argument("--disable-backgrounding-occluded-windows")
        options.add_argument("--disable-renderer-backgrounding")
        options.add_argument("--disable-gpu")
        # Capture browser console output so tests can inspect JS errors.
        options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
        prefs = {
            "profile.password_manager_leak_detection": False,
        }
        if download_dir:
            prefs["download.default_directory"] = download_dir
            prefs["download.prompt_for_download"] = False
            prefs["download.directory_upgrade"] = True
        options.add_experimental_option("prefs", prefs)
        if os.getenv("CI"):
            options.binary_location = "/usr/bin/google-chrome-stable"
            if os.getenv("DEBUG_MODE") != "1":
                options.add_argument("--headless=new")
                # HeadlessChrome does not pass the app's browser-check regex,
                # so use a standard Chrome user agent for automated tests unless
                # the caller provided a custom one.
                if not user_agent:
                    user_agent = (
                        "Mozilla/5.0 (X11; Linux x86_64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/150.0.0.0 Safari/537.36"
                    )
            options.add_argument("--disable-gpu")
            # Containers and busy runners can have a small /dev/shm, which
            # makes Chrome hang during startup.
            options.add_argument("--disable-dev-shm-usage")
            if os.geteuid() == 0:
                # Chrome cannot use its sandbox when running as root, which is
                # the case inside the Forgejo runner containers.
                options.add_argument("--no-sandbox")
            wait_time = 20
        else:
            # A developer machine without an X display otherwise starts a real
            # Chrome window offscreen, where CSS entry animations can stall and
            # make Selenium waits flaky. Use headless mode unless DISPLAY is set.
            if not os.getenv("DISPLAY"):
                options.add_argument("--headless=new")
                if not user_agent:
                    user_agent = (
                        "Mozilla/5.0 (X11; Linux x86_64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/150.0.0.0 Safari/537.36"
                    )
            wait_time = 10
        if user_agent:
            options.add_argument(f"user-agent={user_agent}")
        for i in range(number):
            driver_env = os.environ.copy()
            if os.getenv("CI") and os.getenv("DEBUG_MODE") == "1" and i < 2:
                driver_env["DISPLAY"] = f":{99 - i}"
            driver = webdriver.Chrome(
                service=ChromiumService(
                    ChromeDriverManager(
                        chrome_type=ChromeType.GOOGLE
                    ).install(),
                    env=driver_env,
                ),
                options=options,
            )
            # Set sizes of browsers so that all buttons are visible.
            driver.set_window_position(0, 0)
            driver.set_window_size(1920, 1080)
            # The File System Access API's save picker cannot be completed in
            # automated test runs (there is no interactive user), so disable it
            # and let exporters fall back to a regular browser download.
            driver.execute_cdp_cmd(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": "window.showSaveFilePicker = undefined;"},
            )
            if download_dir:
                # Headless Chrome ignores the download-directory pref for
                # blob/anchor downloads. Driving the download behaviour over CDP
                # reliably writes them to the target directory.
                try:
                    driver.execute_cdp_cmd(
                        "Browser.setDownloadBehavior",
                        {
                            "behavior": "allow",
                            "downloadPath": download_dir,
                            "eventsEnabled": True,
                        },
                    )
                except Exception:
                    driver.execute_cdp_cmd(
                        "Page.setDownloadBehavior",
                        {"behavior": "allow", "downloadPath": download_dir},
                    )
            drivers.append(driver)
        cls.drivers = drivers
        return {"clients": clients, "drivers": drivers, "wait_time": wait_time}

    def setUp(self):
        # Clear ContentType cache during testing to prevent FK constraint errors
        # Content types get new IDs after each test but cached values don't update
        ContentType.objects.clear_cache()
        self.addCleanup(ContentType.objects.clear_cache)
        return super().setUp()

    def tearDown(self):
        # Source: https://stackoverflow.com/a/39606065
        result = self._outcome.result
        ok = all(
            test != self for test, text in result.errors + result.failures
        )
        if ok:
            for driver in self.drivers:
                self.leave_site(driver)
        else:
            if not os.path.exists("screenshots"):
                os.makedirs("screenshots")
            for id, driver in enumerate(self.drivers, start=1):
                screenshotfile = (
                    f"screenshots/driver{id}-{self._testMethodName}.png"
                )
                logger.info(f"Saving {screenshotfile}")
                driver.save_screenshot(screenshotfile)
                self.leave_site(driver)
        return super().tearDown()

    def raise_window(self, driver):
        """Bring the driver's browser window to the front.

        Chrome freezes rendering (and with it CSS animations) for windows
        that are fully occluded by another window. Multi-driver tests leave
        the first browser in the background, so a dialog that animates in
        from opacity 0 stays stuck at its first frame and its text reads as
        empty. No-op under headless Chrome, where windows are not stacked.
        """
        try:
            driver.execute_cdp_cmd("Page.bringToFront", {})
        except WebDriverException:
            pass

    def safe_get(self, driver, url, retries=3):
        """Navigate to url, retrying on transient timeout errors."""
        for attempt in range(retries):
            try:
                driver.get(url)
                return
            except (
                MaxRetryError,
                ReadTimeoutError,
                TimeoutException,
                WebDriverException,
            ):
                if attempt == retries - 1:
                    raise
                time.sleep(1)

    def leave_site(self, driver):
        try:
            driver.execute_script(
                "if (window.theApp && window.theApp.page) {"
                # Only call close() for non-E2EE pages. The E2EE editor's
                # close() schedules an async snapshot + a 300 ms timeout
                # before closing the WebSocket, which can race with the
                # navigation below and leave the browser in a bad state.
                "  if (!window.theApp.page.e2ee && window.theApp.page.close) {"
                "    window.theApp.page.close();"
                "  }"
                "  window.theApp.page = null;"
                "}"
                # Suppress any 'Leave site?' beforeunload dialog so that
                # driver.get() below cannot be blocked by it.
                "window.onbeforeunload = null;"
            )
        except (MaxRetryError, ReadTimeoutError, WebDriverException):
            pass
        try:
            driver.get("data:,")
        except (MaxRetryError, ReadTimeoutError, WebDriverException):
            pass


class BrowserThread(threading.Thread):
    """A thread for parallel browser actions that propagates exceptions on join().

    Unlike forked multiprocessing.Process children, threads do not share open
    chromedriver TCP sockets with the parent process and exceptions raised in
    the worker are re-raised in the joining thread instead of being lost in a
    child process exit code.
    """

    def __init__(self, target=None, args=(), kwargs=None, **rest):
        super().__init__(daemon=True, **rest)
        self._target_fn = target
        self._args = tuple(args or ())
        self._kwargs = dict(kwargs or {})
        self._exc = None

    def run(self):
        if self._target_fn is not None:
            try:
                self._target_fn(*self._args, **self._kwargs)
            except BaseException as exc:  # noqa: BLE001 - re-raised in join()
                self._exc = exc

    def join(self, timeout=None):
        super().join(timeout)
        if self._exc is not None and not self.is_alive():
            exc = self._exc
            self._exc = None
            raise exc
