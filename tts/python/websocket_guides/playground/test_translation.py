import unittest
from unittest.mock import Mock, patch

import replies
import translation


def answer(content, finish_reason="stop"):
    response = Mock(ok=True)
    response.json.return_value = {
        "choices": [{"message": {"content": content}, "finish_reason": finish_reason}]}
    return response


class TranslateTest(unittest.TestCase):
    def translate(self, text, content, language="es-MX", **kwargs):
        with patch("translation.requests.post", return_value=answer(content, **kwargs)) as post:
            result = translation.translate(text, language, "test-key", "test-model")
        self.request = post.call_args
        return result

    def test_tags_the_translation_with_its_language(self):
        self.assertEqual(self.translate("Hello.", " నమస్కారం. \n", "te-IN"), '<lang lang="te-IN">నమస్కారం.</lang>')
        self.assertEqual(self.request.args[0], replies.ROUTER_URL)
        self.assertEqual(self.request.kwargs["headers"], {"Authorization": "Basic test-key"})
        body = self.request.kwargs["json"]
        self.assertEqual(body["model"], "test-model")
        self.assertIn("into Telugu", body["messages"][0]["content"])
        self.assertEqual(body["messages"][1], {"role": "user", "content": "Hello."})

    def test_tenglish_has_its_own_prompt_and_the_telugu_tag(self):
        result = self.translate("Your flight is on time.", "మీ flight on time ఉంది.", "tenglish")
        self.assertEqual(result, '<lang lang="te-IN">మీ flight on time ఉంది.</lang>')
        prompt = self.request.kwargs["json"]["messages"][0]["content"]
        self.assertIn("into Tenglish", prompt)
        self.assertNotIn("usual script", prompt)

    def test_replaces_the_original_language_tags(self):
        result = self.translate('<lang lang="en-US">The dog</lang> <lang lang="es-MX">corre.</lang>',
                                '<lang lang="fr">Le chien court.</lang>', "fr-FR")
        self.assertEqual(self.request.kwargs["json"]["messages"][1]["content"], "The dog corre.")
        self.assertEqual(result, '<lang lang="fr-FR">Le chien court.</lang>')

    def test_keeps_markup_even_when_word_order_moves_it(self):
        result = self.translate("[whisper] Code <verbatim>KX7Q2</verbatim> is ready.",
                                "<verbatim>KX7Q2</verbatim> [whisper] está listo.")
        self.assertIn("<verbatim>KX7Q2</verbatim> [whisper]", result)

    def test_keeps_language_tags_inside_verbatim(self):
        code = '<verbatim><lang lang="en-US">A1</lang></verbatim>'
        result = self.translate(f'<lang lang="en-US">Code {code}</lang>', f'<lang lang="es">Código {code}</lang>')
        self.assertEqual(self.request.kwargs["json"]["messages"][1]["content"], f"Code {code}")
        self.assertEqual(result, f'<lang lang="es-MX">Código {code}</lang>')

    def test_rejects_changed_or_missing_markup(self):
        for content in ("[susurra] Hola.", "Hola."):
            with self.subTest(content), self.assertRaisesRegex(ValueError, "markup"):
                self.translate("[whisper] Hello.", content)

    def test_rejects_empty_and_cut_off_translations(self):
        for content in (None, "  "):
            with self.subTest(content), self.assertRaisesRegex(ValueError, "no translation"):
                self.translate("Hello.", content)
        with self.assertRaisesRegex(ValueError, "cut off"):
            self.translate("Hello.", "Ho", finish_reason="length")

    def test_checks_its_input_before_calling_the_llm(self):
        with patch("translation.requests.post") as post:
            for text, language in (("Hello.", "xx-XX"), ("  ", "es-MX"), ('<lang lang="en-US"></lang>', "es-MX")):
                with self.subTest(text=text, language=language), self.assertRaises(ValueError):
                    translation.translate(text, language, "test-key")
        post.assert_not_called()

    def test_drops_a_stray_leading_character_and_rejects_others(self):
        self.assertEqual(self.translate("Hello.", "\ufffdనమస్కారం.", "te-IN"), '<lang lang="te-IN">నమస్కారం.</lang>')
        with self.assertRaisesRegex(ValueError, "broken characters"):
            self.translate("Hello.", "నమ\ufffdస్కారం.", "te-IN")

    def test_http_errors_say_why(self):
        response = Mock(ok=False, status_code=400, text='{"error": "unknown model"}')
        with patch("translation.requests.post", return_value=response), \
                self.assertRaisesRegex(ValueError, "HTTP 400: .*unknown model"):
            translation.translate("Hello.", "es-MX", "test-key")


if __name__ == "__main__":
    unittest.main()
