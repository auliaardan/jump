from django.contrib.auth import SESSION_KEY, get_user_model
from django.test import TestCase
from django.urls import reverse


class AccountTests(TestCase):
    def test_signup_and_authentication(self):
        password = "Example-Participant-2027!"
        response = self.client.post(reverse("signup"), {
            "username": "participant",
            "email": "participant@example.test",
            "nama_lengkap": "Test Participant",
            "nik": "0000000000000001",
            "institution": "Test Hospital",
            "Nomor_telpon": "08000000001",
            "password1": password,
            "password2": password,
        })
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
        user = get_user_model().objects.get(username="participant")
        self.assertTrue(user.check_password(password))

        login = reverse("login")
        self.client.post(login, {"username": user.username, "password": "incorrect"})
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.client.post(login, {"username": user.username, "password": password})
        self.assertEqual(self.client.session[SESSION_KEY], str(user.pk))
        self.assertEqual(self.client.get(reverse("order_history")).status_code, 200)

    def test_incomplete_profile_redirects_to_completion(self):
        user = get_user_model().objects.create_user(username="incomplete")
        self.client.force_login(user)
        self.assertRedirects(self.client.get(reverse("order_history")), reverse("complete_profile"))
