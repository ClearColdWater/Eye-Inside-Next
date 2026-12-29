#pragma once

#include <pybind11/pybind11.h>

#include <cmath>
#include <concepts>
#include <cstdint>
#include <initializer_list>
#include <limits>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <type_traits>

namespace eye_inside {
namespace py = pybind11;

// Reserve the filter's 4*sqrt(N) extra slots without overflowing uint32_t.
inline constexpr auto max_particle_count = std::numeric_limits<uint32_t>::max() - 4u * 65536u;

struct Field {
    const char* key;
    const char* label;
    const char* description;
    std::optional<double> min = {}, max = {};
    bool exclusive_min = false;
    const char* auto_description = nullptr;
    const char* requires_positive = nullptr;
    bool advanced = false;
};

inline Field advanced(Field field) {
    field.advanced = true;
    return field;
}

template<class Enum>
struct Choice {
    const char* id;
    const char* label;
    Enum value;
};

// The same registration pass describes a core, resolves previews and applies
// manual overrides. The current C++ value supplies the default. A dynamic
// field has a policy description instead of a frozen value in the schema.
class Settings {
    const py::dict& overrides_;
    std::string group_, subgroup_;

    py::dict describe(const Field& field, const char* type) const {
        if (effective.contains(field.key))
            throw std::invalid_argument(std::string("Duplicate field ") + field.key);
        py::dict spec;
        spec["key"] = field.key;
        spec["label"] = field.label;
        spec["type"] = type;
        spec["description"] = field.description;
        spec["group"] = group_;
        spec["subgroup"] = subgroup_;
        spec["auto"] = field.auto_description != nullptr;
        if (field.advanced) spec["advanced"] = true;
        if (field.auto_description) spec["auto_description"] = field.auto_description;
        if (field.requires_positive) spec["requires_positive"] = field.requires_positive;
        return spec;
    }

    template<class T>
    static T read(py::handle input, const Field& field) {
        const auto invalid = [&] {
            return std::invalid_argument(std::string("Invalid value for ") + field.key);
        };
        if constexpr (std::same_as<T, bool>) {
            if (!py::isinstance<py::bool_>(input)) throw invalid();
        } else {
            if (py::isinstance<py::bool_>(input) ||
                !(py::isinstance<py::int_>(input) ||
                  (std::floating_point<T> && py::isinstance<py::float_>(input)))) throw invalid();
        }
        T value;
        try {
            value = input.cast<T>();
        } catch (const py::cast_error&) {
            throw invalid();
        }
        if (!std::isfinite(value) ||
            (field.min && (field.exclusive_min ? value <= *field.min : value < *field.min)) ||
            (field.max && value > *field.max)) throw invalid();
        return value;
    }

public:
    py::list schema;
    py::dict effective;

    explicit Settings(const py::dict& overrides) : overrides_(overrides) {}

    void group(const char* group, const char* subgroup = "") {
        group_ = group;
        subgroup_ = subgroup;
    }

    template<class Parameters, class T>
    void add(Parameters& parameters, T Parameters::* member, const Field& field) {
        static_assert(std::integral<T> || std::floating_point<T>);
        constexpr bool flag = std::same_as<T, bool>;
        auto& value = parameters.*member;
        const bool dynamic = field.auto_description != nullptr;
        if (flag && dynamic) throw std::invalid_argument("Auto requires a numeric field");
        auto spec = describe(field, flag ? "bool" : std::integral<T> ? "int" : "float");
        spec["default"] = dynamic ? py::none() : py::cast(value);
        if constexpr (std::integral<T> && !flag) {
            spec["min"] = field.min ? py::cast(static_cast<T>(*field.min))
                                    : py::cast(std::numeric_limits<T>::lowest());
            spec["max"] = field.max ? py::cast(static_cast<T>(*field.max))
                                    : py::cast(std::numeric_limits<T>::max());
        } else {
            if (field.min) spec["min"] = *field.min;
            if (field.max) spec["max"] = *field.max;
        }
        if (field.exclusive_min) spec["exclusive_min"] = true;
        schema.append(spec);
        if (overrides_.contains(field.key))
            value = read<T>(overrides_[field.key], field);
        effective[field.key] = value;
    }

    // Persist stable option IDs. Enum ordinals and localized labels can change
    // without altering the meaning of a user's selection.
    template<class Parameters, class T> requires std::is_enum_v<T>
    void add(Parameters& parameters, T Parameters::* member, const Field& field,
             std::initializer_list<Choice<std::type_identity_t<T>>> choices) {
        if (field.auto_description) throw std::invalid_argument("Auto requires a numeric field");
        auto spec = describe(field, "enum");
        auto& value = parameters.*member;
        const bool manual = overrides_.contains(field.key);
        py::list options;
        std::set<std::string> ids;
        std::set<T> values;
        std::optional<T> selected;
        for (auto& choice : choices) {
            if (!choice.id || !*choice.id || !ids.insert(choice.id).second ||
                !values.insert(choice.value).second)
                throw std::invalid_argument(std::string("Invalid or duplicate choice in ") + field.key);
            py::dict option;
            option["id"] = choice.id;
            option["label"] = choice.label;
            options.append(option);
            if (choice.value == value) spec["default"] = choice.id;
            if (manual && py::str(choice.id).equal(overrides_[field.key])) selected = choice.value;
        }
        if (!spec.contains("default") || (manual && !selected))
            throw std::invalid_argument(std::string("Invalid value for ") + field.key);
        spec["options"] = options;
        schema.append(spec);
        if (manual) value = *selected;
        effective[field.key] = manual ? overrides_[field.key] : spec["default"];
    }

    void validate_keys() const {
        for (auto [key, value] : overrides_) {
            if (!effective.contains(key))
                throw std::invalid_argument("Unknown core setting " + py::str(key).cast<std::string>());
        }
    }
};
} // namespace eye_inside
