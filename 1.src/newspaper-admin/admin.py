import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import NoAlertPresentException, TimeoutException
import shutil

BASE_URL = "http://newspaper-web:5000"
ADMIN_CREDENTIALS = {"username": "admin", "password": "rV2ft15TSC0UzkLq6ifZ"}
INTERVAL = 30

def create_driver():
    chrome_options = webdriver.ChromeOptions()
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--ignore-certificate-errors")
    chrome_options.add_argument("--disable-features=Upgrade-Insecure-Requests")
    chrome_options.add_argument("--disable-features=BlockInsecurePrivateNetworkRequests")

    chromedriver_path = shutil.which("chromedriver")
    if not chromedriver_path:
        raise RuntimeError("chromedriver not found in PATH inside container")

    service = Service(chromedriver_path)
    return webdriver.Chrome(service=service, options=chrome_options)

def login(driver):
    driver.get(f"{BASE_URL}/login")

    username_input = driver.find_element(By.NAME, "username")
    password_input = driver.find_element(By.NAME, "password")
    login_button = driver.find_element(By.XPATH, "//button[@type='submit']")

    username_input.send_keys(ADMIN_CREDENTIALS["username"])
    password_input.send_keys(ADMIN_CREDENTIALS["password"])
    login_button.click()

    time.sleep(2)
    if driver.current_url.endswith("/profile") or "profile" in driver.page_source:
        print("[INFO] Login successful!")
        return True
    else:
        print("[ERROR] Login failed!")
        return False
    
def handle_alert(driver):
    """Обрабатывает alert диалоги, если они присутствуют"""
    try:
        alert = driver.switch_to.alert
        alert_text = alert.text
        print(f"[INFO] Alert detected: {alert_text}")
        alert.accept()  # Принимаем alert (нажимаем OK)
        print("[INFO] Alert closed")
        return True
    except NoAlertPresentException:
        return False
    except Exception as e:
        print(f"[WARNING] Error handling alert: {e}")
        return False

def visit_news(driver):
    try:
        driver.get(f"{BASE_URL}/news")
        print("[INFO] /news visited")
        
        handle_alert(driver)
        
        time.sleep(1)
        handle_alert(driver)
        
        return "News" in driver.page_source or driver.title != ""
    except Exception as e:
        print(f"[ERROR] Error visiting /news: {e}")
        handle_alert(driver)
        return False

def main():
    driver = create_driver()
    if not login(driver):
        driver.quit()
        return

    while True:
        visit_news(driver)
        time.sleep(INTERVAL)

if __name__ == "__main__":
    main()

