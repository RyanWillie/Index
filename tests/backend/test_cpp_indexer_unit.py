"""Tests for the C++ indexer."""
import pytest

from services.cpp_indexer import CppIndexer


@pytest.fixture
def indexer():
    return CppIndexer()


def test_language_and_extensions(indexer):
    assert indexer.language == "cpp"
    assert ".cpp" in indexer.extensions
    assert ".hpp" in indexer.extensions
    assert ".h" in indexer.extensions
    assert ".cc" in indexer.extensions


def test_index_class(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "vehicle.cpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "class Vehicle : public Entity {\n"
        "public:\n"
        "    void start();\n"
        "    int getSpeed() const;\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    ids = {c.id for c in result.components}
    assert "p::vehicle" in ids
    assert "p::vehicle::Vehicle" in ids

    vehicle = next(c for c in result.components if c.name == "Vehicle")
    assert vehicle.type == "class"
    assert vehicle.language == "cpp"
    assert "Entity" in vehicle.metadata["bases"]
    assert "start" in vehicle.metadata["methods"]
    assert "getSpeed" in vehicle.metadata["methods"]


def test_index_class_with_inline_methods(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "point.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "class Point {\n"
        "public:\n"
        "    int getX() { return x_; }\n"
        "    int getY() { return y_; }\n"
        "private:\n"
        "    int x_;\n"
        "    int y_;\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    ids = {c.id for c in result.components}
    assert "p::point::Point::getX" in ids
    assert "p::point::Point::getY" in ids

    get_x = next(c for c in result.components if c.name == "getX")
    assert get_x.type == "method"
    assert get_x.language == "cpp"


def test_index_struct(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "config.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "struct Config {\n"
        "    int width;\n"
        "    int height;\n"
        "    bool fullscreen;\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    config = next(c for c in result.components if c.name == "Config")
    assert config.type == "struct"
    assert config.language == "cpp"


def test_index_function(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "utils.cpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "int factorial(int n) {\n"
        "    if (n <= 1) return 1;\n"
        "    return n * factorial(n - 1);\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    factorial = next(c for c in result.components if c.name == "factorial")
    assert factorial.type == "function"
    assert factorial.language == "cpp"
    assert "n" in factorial.metadata["params"]
    assert factorial.metadata["return_type"] == "int"


def test_index_namespace(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "math.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "namespace math {\n"
        "    int add(int a, int b) {\n"
        "        return a + b;\n"
        "    }\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    ids = {c.id for c in result.components}
    assert "p::math::math" in ids

    ns = next(c for c in result.components if c.name == "math" and c.type == "namespace")
    assert ns.language == "cpp"

    # Function inside namespace
    assert "p::math::math::add" in ids
    add_fn = next(c for c in result.components if c.name == "add")
    assert add_fn.type == "function"


def test_index_nested_namespace(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "geometry.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "namespace geo {\n"
        "    namespace shapes {\n"
        "        class Circle {\n"
        "        public:\n"
        "            double area();\n"
        "        };\n"
        "    }\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    ids = {c.id for c in result.components}
    assert "p::geometry::geo" in ids
    assert "p::geometry::geo::shapes" in ids
    assert "p::geometry::geo::shapes::Circle" in ids

    circle = next(c for c in result.components if c.name == "Circle")
    assert circle.type == "class"
    assert "area" in circle.metadata["methods"]


def test_index_enum(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "color.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "enum Color {\n"
        "    Red,\n"
        "    Green,\n"
        "    Blue\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    color = next(c for c in result.components if c.name == "Color")
    assert color.type == "enum"
    assert color.language == "cpp"
    assert "Red" in color.metadata["members"]
    assert "Green" in color.metadata["members"]
    assert "Blue" in color.metadata["members"]
    assert color.metadata["is_scoped"] is False


def test_index_scoped_enum(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "direction.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "enum class Direction {\n"
        "    North,\n"
        "    South,\n"
        "    East,\n"
        "    West\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    direction = next(c for c in result.components if c.name == "Direction")
    assert direction.type == "enum"
    assert direction.metadata["is_scoped"] is True
    assert "North" in direction.metadata["members"]
    assert "West" in direction.metadata["members"]


def test_index_template_class(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "container.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "template <typename T>\n"
        "class Container {\n"
        "public:\n"
        "    void push(T item) {}\n"
        "    T pop() { return T(); }\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    container = next(c for c in result.components if c.name == "Container")
    assert container.type == "class"
    assert container.metadata.get("is_template") is True
    assert "push" in container.metadata["methods"]
    assert "pop" in container.metadata["methods"]


def test_index_template_function(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "algo.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "template <typename T>\n"
        "T max_of(T a, T b) {\n"
        "    return a > b ? a : b;\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    max_of = next(c for c in result.components if c.name == "max_of")
    assert max_of.type == "function"
    assert max_of.metadata.get("is_template") is True
    assert "a" in max_of.metadata["params"]
    assert "b" in max_of.metadata["params"]


def test_index_includes(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "main.cpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        '#include <iostream>\n'
        '#include <vector>\n'
        '#include "config.hpp"\n'
        '\n'
        'int main() {\n'
        '    return 0;\n'
        '}\n'
    )

    result = indexer.index_file("p", str(root), str(f))

    imports = result._imports
    modules = [i["module"] for i in imports]
    assert "iostream" in modules
    assert "vector" in modules
    assert "config.hpp" in modules

    # Check system vs local
    iostream = next(i for i in imports if i["module"] == "iostream")
    assert iostream["is_system"] is True
    config = next(i for i in imports if i["module"] == "config.hpp")
    assert config["is_system"] is False


def test_index_header_file_language(indexer, tmp_path):
    """Test that .h files get language='cpp'."""
    root = tmp_path / "project"
    f = root / "types.h"
    f.parent.mkdir(parents=True)
    f.write_text(
        "struct Point {\n"
        "    int x;\n"
        "    int y;\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    module = next(c for c in result.components if c.type == "module")
    assert module.language == "cpp"

    point = next(c for c in result.components if c.name == "Point")
    assert point.language == "cpp"


def test_contains_relationships(indexer, tmp_path):
    """Test that contains relationships are created for all component types."""
    root = tmp_path / "project"
    f = root / "mixed.cpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "namespace ns {\n"
        "    class Foo {\n"
        "    public:\n"
        "        void bar() {}\n"
        "    };\n"
        "    int helper() { return 1; }\n"
        "}\n"
        "enum Status { Ok, Error };\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    module_id = "p::mixed"
    rel_ids = {r.id for r in result.relationships}

    # module -> namespace
    assert f"{module_id}->contains->p::mixed::ns" in rel_ids
    # namespace -> class
    assert "p::mixed::ns->contains->p::mixed::ns::Foo" in rel_ids
    # class -> method
    assert "p::mixed::ns::Foo->contains->p::mixed::ns::Foo::bar" in rel_ids
    # namespace -> function
    assert "p::mixed::ns->contains->p::mixed::ns::helper" in rel_ids
    # module -> enum
    assert f"{module_id}->contains->p::mixed::Status" in rel_ids


def test_virtual_and_static_detection(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "base.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "class Base {\n"
        "public:\n"
        "    virtual void update() {}\n"
        "    static int count() { return 0; }\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    update = next(c for c in result.components if c.name == "update")
    assert update.metadata["is_virtual"] is True
    assert update.metadata["is_static"] is False

    count = next(c for c in result.components if c.name == "count")
    assert count.metadata["is_virtual"] is False
    assert count.metadata["is_static"] is True


def test_code_snippet_caps_at_ten_lines(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "long.cpp"
    f.parent.mkdir(parents=True)
    lines = ["int big_func() {"] + [f"    int x{i} = {i};" for i in range(30)] + ["}"]
    f.write_text("\n".join(lines))

    result = indexer.index_file("p", str(root), str(f))

    func = next(c for c in result.components if c.name == "big_func")
    snippet_lines = func.code_snippet.split("\n")
    assert len(snippet_lines) <= 10


def test_forward_declaration_skipped(indexer, tmp_path):
    """Forward declarations (no body) should not create components."""
    root = tmp_path / "project"
    f = root / "fwd.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "class ForwardDeclared;\n"
        "struct AnotherForward;\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    names = {c.name for c in result.components}
    assert "ForwardDeclared" not in names
    assert "AnotherForward" not in names


def test_struct_with_bases(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "derived.hpp"
    f.parent.mkdir(parents=True)
    f.write_text(
        "struct Derived : Base {\n"
        "    int value;\n"
        "};\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    derived = next(c for c in result.components if c.name == "Derived")
    assert derived.type == "struct"
    assert "Base" in derived.metadata["bases"]
