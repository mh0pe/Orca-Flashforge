import unittest
from inventory import inspect_source


class SourceInventoryTests(unittest.TestCase):
    def inspect(self, source, ranges=(), path="sample.cpp"):
        return inspect_source(source.encode(), ranges, path)

    def test_inline_body_and_declaration_are_distinct(self):
        item = self.inspect("struct X { int declaration(); int body() { return 1; } };", [[1, 1]])
        self.assertEqual(len(item["explicit_bodies"]), 1)
        self.assertTrue(item["explicit_bodies"][0]["intersects_changed_lines"])

    def test_nested_lambda_is_its_own_body(self):
        item = self.inspect("int f() { return []() { return 3; }(); }")
        self.assertEqual(len(item["explicit_bodies"]), 2)

    def test_inactive_platform_body_is_not_silently_deleted(self):
        item = self.inspect("#if _WIN32\nint f() { return 1; }\n#else\nint g() { return 2; }\n#endif\n")
        self.assertEqual(len(item["explicit_bodies"]), 2)
        self.assertTrue(item["macro_expansion_not_examined"])

    def test_parse_error_does_not_produce_bodyfree_exemption(self):
        item = self.inspect("class Broken : {")
        self.assertTrue(item["parse_errors"])
        self.assertFalse(item["no_explicit_body_in_clean_parse"])

    def test_empty_translation_unit_retains_macro_qualification(self):
        item = self.inspect("// empty\n")
        self.assertTrue(item["no_explicit_body_in_clean_parse"])
        self.assertTrue(item["compiler_instantiations_not_enumerated"])

    def test_objcxx_is_not_claimed_parsed_by_cpp(self):
        item = self.inspect("int f() { return 1; }", path="sample.mm")
        self.assertEqual(item["parser_quality"], "requires_objcxx_compiler")

    def test_unrelated_changed_line_does_not_mark_body(self):
        item = self.inspect("int f() { return 1; }\n// change\n", [[2, 2]])
        self.assertFalse(item["explicit_bodies"][0]["intersects_changed_lines"])

    def test_deleted_and_defaulted_functions_have_no_explicit_body(self):
        item = self.inspect("struct X { X() = default; X(const X&) = delete; };")
        self.assertEqual(item["explicit_bodies"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
