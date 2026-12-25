import unittest
from unittest.mock import Mock, patch

import replies
import translation


def answer(content, finish_reason="stop"):
    response = Mock()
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

    def test_replaces_the_original_language_tags(self):
        result = self.translate('<lang lang="en-US">The dog</lang> <lang lang="es-MX">corre.</lang>',
                                '<lang lang="fr">Le chien court.</lang>', "fr-FR")
        self.assertEqual(self.request.kwargs["json"]["messages"][1]["content"], "The dog corre.")
        self.assertEqual(result, '<lang lang="fr-FR">Le chien court.</lang>')

    def test_keeps_markup_even_when_word_order_moves_it(self):
        result = self.translate("[whisper] Code <verbatim>KX7Q2</verbatim> is ready.",
                                "<verbatim>KX7Q2</verbatim> [whisper] está listo.")
        self.assertIn("<verbatim>KX7Q2</verbatim> [whisper]", result)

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

    def test_http_errors_reach_the_caller(self):
        response = answer("Hola.")
        response.raise_for_status.side_effect = translation.requests.HTTPError("401 Unauthorized")
        with patch("translation.requests.post", return_value=response), self.assertRaises(translation.requests.HTTPError):
            translation.translate("Hello.", "es-MX", "test-key")


if __name__ == "__main__":
    unittest.main()
