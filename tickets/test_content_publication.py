from django.contrib import admin
from django.test import RequestFactory, TestCase
from django.urls import reverse
from .tests import participant

from .models import (
    ConferenceEdition, ConferenceSiteSettings, Seminar, Sponsor, SymposiumFaculty, TicketCategory, WelcomingSpeech,
    WebsiteContent, WhatsAppNumber, about_us, email_contact, landing_page, seminars_page,
)


class ContentPublicationTests(TestCase):
    def page(self, route="seminar_list"):
        response = self.client.get(reverse(route))
        self.assertEqual(response.status_code, 200)
        return response

    def assert_section(self, page, section, shown):
        check = self.assertContains if shown else self.assertNotContains
        check(page, f'id="{section}"')
        check(page, f'href="#{section}"')

    def test_sponsor_publication_tiers_and_media(self):
        landing = landing_page.objects.create()
        draft = Sponsor.objects.create(name="Private", banner="draft.jpg", youtube_video_id="private123")
        landing.sponsor.add(draft)
        for name, tier, order in (("Silver Co", "Small", 0), ("Gold Co", "Medium", 0),
                                  ("Last", "Large", 4), ("First", "Large", 2), ("Second", "Large", 2)):
            Sponsor.objects.create(
                name=name, category=tier, display_order=order, is_published=True,
                image=f"{name}.png", banner=f"{name}.jpg", youtube_video_id="video123" if name == "First" else "",
            )
        for route in ("seminar_list", "sponsors"):
            page = self.page(route)
            self.assertNotContains(page, "draft.jpg")
            self.assertNotContains(page, "private123")
            self.assertNotContains(page, "Private")
            self.assertContains(page, "First.png")
            self.assertContains(page, "Second.jpg")
            self.assertContains(page, "youtube.com/watch?v=video123")
            html = page.content.decode()
            positions = [html.index(value) for value in (
                ">Platinum<", 'alt="First"', 'alt="Second"', 'alt="Last"', ">Gold<", ">Silver<",
            )]
            self.assertEqual(positions, sorted(positions))
        self.assertContains(page, "youtube-nocookie.com/embed/video123")
        self.assertContains(page, "First.jpg")
        Sponsor.objects.update(is_published=False)
        self.assert_section(self.page(), "sponsors", False)
        self.assertContains(self.page("sponsors"), "Partners will be announced here.")

    def test_faculty_scope_grouping_and_order(self):
        previous = seminars_page.objects.create()
        current = seminars_page.objects.create()
        for page, published, name in ((previous, True, "Earlier"), (current, False, "Hidden")):
            SymposiumFaculty.objects.create(symposium_page=page, name=name, is_published=published,
                                            scientific_category="Private specialty")
        for name, category, order in (("Last", "   ", 3), ("First", "  Oncology  ", 1), ("Second", "oncology", 1)):
            SymposiumFaculty.objects.create(
                name=name, scientific_category=category, display_order=order, symposium_page=current,
                is_published=True, title="Professor" if order == 1 else "",
                role="  Moderator  " if order == 1 else "", institution="FKUI" if order == 1 else "",
            )
        WebsiteContent.objects.create().faculties.set(current.faculties.all())
        for route in ("seminar_list", "seminar_page", "faculties"):
            page = self.page(route)
            people = page.context["faculties"]
            if route == "seminar_list":
                self.assertEqual([p["name"] for p in people], ["First", "Second", "Last"])
                self.assertNotContains(page, ">Earlier<")
                self.assertNotContains(page, "faculty-search")
                self.assertContains(page, "View all 4 faculty")
                continue
            self.assertContains(page, "Private specialty")
            self.assertNotContains(page, ">Hidden<")
            self.assertContains(page, ">Earlier<")
            self.assertContains(page, 'aria-pressed="false">Oncology</button>', count=1)
            self.assertContains(page, 'class="faculty-filter" data-category=', count=3)
            self.assertContains(page, 'aria-pressed="false">General faculty</button>', count=1)
            self.assertContains(page, '<h3>Oncology</h3>', count=1)
            self.assertContains(page, '<h3>General faculty</h3>', count=1)
            self.assertContains(page, 'Showing 4 of 4 faculty')
            for phrase in ("All faculty", "Professor", "Moderator", "FKUI", "Clear filters", "No matching faculty"):
                self.assertContains(page, phrase)
            self.assertNotContains(page, '<p class="small"></p>')
            self.assertNotContains(page, '<p class="topic"></p>')

    def test_speech_selection_and_about_redirect(self):
        address = "Opening remarks " * 50 + "Full closing paragraph"
        first, second, other, draft = [
            WelcomingSpeech.objects.create(
                name=name, title="Chair", speech=address, image="chair.jpg",
                display_order=order, is_published=published,
            ) for name, order, published in (("First chair", 1, True), ("Second chair", 4, True),
                                            ("Other chair", 2, True), ("Draft chair", 0, False))
        ]
        self.assertContains(self.page(), "Other chair")
        landing = WebsiteContent.objects.create()
        self.assert_section(self.page(), "welcome", False)
        landing.welcoming.add(draft)
        self.assert_section(self.page(), "welcome", False)
        landing.welcoming.add(second, first)
        page = self.page()
        self.assertNotContains(page, "Other chair")
        self.assertNotContains(page, "Draft chair")
        self.assertContains(page, "chair.jpg")
        self.assertNotContains(page, "<dialog")
        self.assertNotContains(page, "Read address")
        self.assertContains(page, f'<div class="speech-body"><p>{address}</p></div>', count=2)
        self.assertContains(page, '<footer class="speech-sign">', count=2)
        self.assertContains(page, "<strong>First chair</strong>")
        self.assertContains(page, "<span>Chair</span>", count=2)
        html = page.content.decode()
        self.assertLess(html.index("First chair"), html.index("Second chair"))
        self.assertRedirects(self.client.get(reverse("about_us")), "/#about", fetch_redirect_response=False)

    def test_inline_quote_paragraphs_and_optional_portrait(self):
        speaker = WelcomingSpeech.objects.create(
            name="First speaker", title="President", quote="  Research & practice  ",
            speech="Dear guests,\nWelcome.\n\nOur final paragraph.", image="about_us/portrait.jpg",
            is_published=True,
        )
        page = self.page()
        self.assertContains(page, '<blockquote class="welcome-quote">', count=1)
        self.assertContains(page, "Research &amp; practice")
        self.assertContains(page, speaker.image.url)
        self.assertContains(page, "<p>Dear guests,<br>Welcome.</p>")
        self.assertContains(page, "<p>Our final paragraph.</p>")
        html = page.content.decode()
        self.assertLess(html.index("Research &amp; practice"), html.index("Dear guests,"))
        self.assertLess(html.index("Our final paragraph."), html.index('<footer class="speech-sign">'))

        for quote in ("", "  \n  "):
            WelcomingSpeech.objects.filter(pk=speaker.pk).update(quote=quote, image="")
            page = self.page()
            self.assertNotContains(page, "welcome-quote")
            self.assertNotContains(page, "welcome-portrait")
            self.assertContains(page, "Our final paragraph.")
        WelcomingSpeech.objects.filter(pk=speaker.pk).update(quote="Private quotation", is_published=False)
        page = self.page()
        self.assertNotContains(page, "Private quotation")
        self.assertNotContains(page, "Our final paragraph.")

    def test_homepage_flags_are_independent_of_dedicated_pages(self):
        landing = WebsiteContent.objects.create()
        landing.welcoming.add(WelcomingSpeech.objects.create(name="Host", speech="Welcome", is_published=True))
        Sponsor.objects.create(name="Partner", is_published=True)
        landing.venue_name = "Conference Hall"
        landing.save()
        landing.faculties.add(SymposiumFaculty.objects.create(name="Speaker", is_published=True))
        landing.email_contact.add(email_contact.objects.create(email="contact@example.test"))
        sections = {
            "welcoming_speeches": ("welcome", None), "faculty": ("faculty", "seminar_page"),
            "contacts": ("contact", None), "venue": ("venue", "seminar_page"),
            "sponsors": ("sponsors", "sponsors"),
        }
        for flag, (section, route) in sections.items():
            with self.subTest(section=section):
                WebsiteContent.objects.update(**{"show_" + flag: False})
                page = self.page()
                for anchor, _ in sections.values():
                    self.assert_section(page, anchor, anchor != section)
                if route:
                    self.assert_section(self.page(route), section, True)
                WebsiteContent.objects.update(**{"show_" + flag: True})
        self.assertEqual(landing.welcoming.count(), 1)
        self.assert_section(self.page(), "welcome", True)

    def test_placeholder_content_and_usable_links(self):
        symposium = WebsiteContent.objects.create()
        WebsiteContent.objects.update(venue_name="  Sample Description ", venue_booking_url="invalid")
        symposium.faculties.add(SymposiumFaculty.objects.create(name="   ", is_published=True))
        Sponsor.objects.create(is_published=True)
        WelcomingSpeech.objects.create(name="Name", is_published=True)
        about = symposium
        about.whatsapp_numbers.add(WhatsAppNumber.objects.create(number="bad"))
        about.email_contact.add(email_contact.objects.create(email="invalid"))
        page = self.page()
        for anchor in ("welcome", "faculty", "venue", "contact", "sponsors"):
            self.assert_section(page, anchor, False)
        self.assertNotContains(page, "Sample Description")
        for route in ("seminar_list", "seminar_page"):
            self.assertNotContains(self.page(route), "Sample Description")
        about.whatsapp_numbers.add(WhatsAppNumber.objects.create(number="+62 811-234-567"))
        WebsiteContent.objects.update(venue_booking_url="https://example.test/venue")
        page = self.page()
        self.assertContains(page, "https://wa.me/62811234567")
        self.assertContains(page, "https://example.test/venue")
        self.assertNotContains(page, "mailto:invalid")
        self.assertNotContains(page, "Sample Description")
        WebsiteContent.objects.update(venue_booking_url="", venue_image="hall.png")
        self.assertContains(self.page(), "hall.png")
        symposium.refresh_from_db()
        self.assertEqual(symposium.venue_name, "  Sample Description ")

    def test_no_implicit_creation_or_arbitrary_booklet(self):
        ConferenceEdition.objects.create(year=2027, name="Sample", booklet_url="https://example.test/booklet")
        for route in ("seminar_list", "seminar_page", "sponsors"):
            self.assertNotContains(self.page(route), "booklet")
        for model in (WebsiteContent, landing_page, seminars_page, about_us, WelcomingSpeech, SymposiumFaculty, Sponsor):
            self.assertFalse(model.objects.exists())
        self.assertIsNone(ConferenceSiteSettings.load().active_edition_id)
        WebsiteContent.objects.create(show_booklet=True)
        self.assertNotContains(self.page(), "booklet")

    def test_technical_admin_editable_content_and_deferred_controls(self):
        request = RequestFactory().get("/admin/")
        request.user = participant("editor", staff=True)
        for model in (Sponsor, SymposiumFaculty, WelcomingSpeech):
            fields = admin.site._registry[model].get_form(request).base_fields
            self.assertIn("is_published", fields)
            self.assertIn("display_order", fields)
        flags = admin.site._registry[WebsiteContent].get_form(request).base_fields
        for key in ("show_welcoming_speeches", "show_contacts", "show_venue", "show_sponsors", "show_faculty"):
            self.assertIn(key, flags)
        for model in (Seminar, TicketCategory):
            fields = admin.site._registry[model].get_form(request).base_fields
            self.assertFalse({"is_published", "registration_opens_at", "registration_closes_at"} & fields.keys())

    def test_faculty_topics_and_speaker_categories_are_independent(self):
        symposium = seminars_page.objects.create()
        for name, category, topic, published in (
            ("A", "Surgery", "Renal imaging", True), ("B", "Oncology", "   ", True),
            ("C", "SURGERY", "Surgical planning", True), ("D", "Medicine", "Hidden topic", False),
        ):
            SymposiumFaculty.objects.create(
                symposium_page=symposium, name=name, scientific_category=category, role="Mentor",
                topic=topic, is_published=published,
            )
        speech = WelcomingSpeech.objects.create(
            name="Chair", title="Director", category="  Leadership  ", speech="Full message",
            quote="Introductory words", is_published=True,
        )
        website = WebsiteContent.objects.create()
        website.welcoming.add(speech)
        website.faculties.set(symposium.faculties.all())
        for route in ("seminar_list", "seminar_page", "faculties"):
            page = self.page(route)
            self.assertContains(page, '<span class="tag">Mentor</span>', count=3)
            self.assertContains(page, '<p class="topic">', count=2)
            self.assertNotContains(page, "Hidden topic")
            html = page.content.decode()
            self.assertLess(html.index("Renal imaging"), html.index("Surgical planning"))
            if route != "seminar_list":
                self.assertLess(html.index("Surgical planning"), html.index("<h3>Oncology</h3>"))
        page = self.page()
        self.assertContains(page, '<span class="tag speaker-category">Leadership</span>')
        self.assertContains(page, "Introductory words")
        self.assertContains(page, "Full message")
        speech.category = "  "
        speech.save()
        self.assertNotContains(self.page(), "speaker-category")

    def test_independent_promotions_and_footer(self):
        partner = Sponsor.objects.create(
            name="Partner", is_published=True, image="logo.jpg", banner="banner.jpg",
            youtube_video_id="samplevideo",
        )
        for route in ("seminar_list", "sponsors"):
            page = self.page(route)
            self.assertContains(page, f'href="{partner.banner.url}" target="_blank" rel="noopener noreferrer"')
            self.assertContains(page, 'href="https://www.youtube.com/watch?v=samplevideo"')
            self.assertContains(page, 'src="/media/logo.jpg"', count=1)
            footer = page.content.decode().split('<footer class="footer">')[1]
            self.assertIn('href="#sponsors"', footer)
            for name in ("faculties", "order_history", "my_tickets", "registration", "scicom_page"):
                self.assertIn(f'href="{reverse(name)}"', footer)
        WebsiteContent.objects.create(show_sponsors=False)
        self.assertNotContains(self.page(), 'href="#sponsors"')
