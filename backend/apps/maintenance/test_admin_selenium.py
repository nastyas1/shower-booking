import os

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse
from django.utils import timezone
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from apps.cabins.models import Cabin
from apps.maintenance.models import MaintenanceRequest


class MaintenanceAdminSeleniumTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        options = Options()
        if os.getenv('SELENIUM_HEADLESS', '1').lower() not in {'0', 'false', 'no'}:
            options.add_argument('-headless')
        if firefox_binary := os.getenv('FIREFOX_BINARY'):
            options.binary_location = firefox_binary
        service = Service(
            executable_path=os.getenv('GECKODRIVER') or None,
        )
        cls.browser = webdriver.Firefox(options=options, service=service)
        cls.wait = WebDriverWait(cls.browser, 10)

    @classmethod
    def tearDownClass(cls):
        cls.browser.quit()
        super().tearDownClass()

    def setUp(self):
        self.browser.delete_all_cookies()
        user_model = get_user_model()
        self.admin_user = user_model.objects.create_superuser(
            username='selenium-admin',
            email='selenium-admin@example.com',
            password='selenium-password',
        )
        self.regular_user = user_model.objects.create_user(
            username='selenium-user',
            email='selenium-user@example.com',
            password='selenium-password',
        )
        self.cabin = Cabin.objects.create(number='SEL-01')
        self.maintenance_request = MaintenanceRequest.objects.create(
            cabin=self.cabin,
            reported_by=self.regular_user,
            description='Selenium maintenance request',
        )
        self.admin_index_url = self.live_server_url + reverse('admin:index')
        self.request_list_url = self.live_server_url + reverse(
            'admin:maintenance_maintenancerequest_changelist',
        )

    def tearDown(self):
        self.browser.delete_all_cookies()

    def login(self, username):
        self.browser.get(self.admin_index_url)
        self.wait.until(EC.visibility_of_element_located((By.ID, 'id_username')))
        self.browser.find_element(By.ID, 'id_username').send_keys(username)
        self.browser.find_element(By.ID, 'id_password').send_keys(
            'selenium-password',
        )
        self.browser.find_element(
            By.CSS_SELECTOR,
            '#login-form input[type="submit"]',
        ).click()

    def test_staff_user_can_sign_in_and_open_maintenance_requests(self):
        self.login(self.admin_user.username)

        self.wait.until(EC.url_to_be(self.admin_index_url))
        self.assertIn('Administration', self.browser.page_source)
        self.browser.get(self.request_list_url)
        self.wait.until(
            EC.visibility_of_element_located((By.ID, 'result_list')),
        )
        rows = self.browser.find_elements(By.CSS_SELECTOR, '#result_list tbody tr')
        self.assertEqual(len(rows), 1)
        self.assertIn('SEL-01', rows[0].text)

    def test_regular_user_cannot_sign_in_to_admin(self):
        self.login(self.regular_user.username)

        self.wait.until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, '.errornote'),
            ),
        )
        self.assertIn('staff account', self.browser.page_source)
        self.assertIn('/admin/login/', self.browser.current_url)

    def test_admin_can_search_for_a_maintenance_request(self):
        other_cabin = Cabin.objects.create(number='SEL-02')
        MaintenanceRequest.objects.create(
            cabin=other_cabin,
            reported_by=self.regular_user,
            description='Another maintenance issue',
        )
        self.login(self.admin_user.username)
        self.wait.until(EC.url_to_be(self.admin_index_url))

        self.browser.get(self.request_list_url)
        search = self.wait.until(
            EC.visibility_of_element_located((By.ID, 'searchbar')),
        )
        search.send_keys('Selenium maintenance request')
        self.browser.find_element(
            By.CSS_SELECTOR,
            '#changelist-search input[type="submit"]',
        ).click()

        self.wait.until(
            EC.text_to_be_present_in_element(
                (By.ID, 'result_list'),
                'SEL-01',
            ),
        )
        rows = self.browser.find_elements(By.CSS_SELECTOR, '#result_list tbody tr')
        self.assertEqual(len(rows), 1)
        self.assertNotIn('SEL-02', rows[0].text)

    def test_admin_can_filter_requests_by_status(self):
        resolved_cabin = Cabin.objects.create(number='SEL-02')
        MaintenanceRequest.objects.create(
            cabin=resolved_cabin,
            reported_by=self.regular_user,
            description='Resolved maintenance request',
            status=MaintenanceRequest.Status.RESOLVED,
            resolved_at=timezone.now(),
        )
        self.login(self.admin_user.username)
        self.wait.until(EC.url_to_be(self.admin_index_url))

        self.browser.get(self.request_list_url)
        self.wait.until(
            EC.visibility_of_element_located((By.ID, 'result_list')),
        )
        self.browser.find_element(
            By.CSS_SELECTOR,
            '#changelist-filter a[href*="status__exact=open"]',
        ).click()

        self.wait.until(
            EC.url_contains('status__exact=open'),
        )
        rows = self.browser.find_elements(By.CSS_SELECTOR, '#result_list tbody tr')
        self.assertEqual(len(rows), 1)
        self.assertIn('SEL-01', rows[0].text)
        self.assertIn('Open', rows[0].text)

    def test_admin_can_resolve_a_maintenance_request_and_see_updated_status(self):
        self.login(self.admin_user.username)
        self.wait.until(EC.url_to_be(self.admin_index_url))

        self.browser.get(self.request_list_url)
        self.wait.until(
            EC.visibility_of_element_located((By.ID, 'result_list')),
        )
        row = self.browser.find_element(
            By.CSS_SELECTOR,
            '#result_list tbody tr',
        )
        row.find_element(
            By.CSS_SELECTOR,
            'input[name="_selected_action"]',
        ).click()
        Select(
            self.browser.find_element(By.NAME, 'action'),
        ).select_by_value('resolve_requests')
        self.browser.find_element(
            By.CSS_SELECTOR,
            'button[name="index"]',
        ).click()

        self.wait.until(
            EC.text_to_be_present_in_element(
                (By.CSS_SELECTOR, '.messagelist'),
                '1 maintenance request(s) resolved.',
            ),
        )
        updated_row = self.browser.find_element(
            By.CSS_SELECTOR,
            '#result_list tbody tr',
        )
        self.assertIn('Resolved', updated_row.text)
        self.maintenance_request.refresh_from_db()
        self.assertEqual(
            self.maintenance_request.status,
            MaintenanceRequest.Status.RESOLVED,
        )
