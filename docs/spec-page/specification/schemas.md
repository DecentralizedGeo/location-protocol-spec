## Formal Schemas and Data Validation

This document provides the definitive formal schemas for the Location Protocol, alongside comprehensive procedures for data validation and guidelines for schema evolution. The schemas are designed to be precise, implementable, and extensible, serving as the canonical reference for developers and validation tool implementers.

### Schema Definitions

The Location Protocol uses JSON Schema to formally define the structure, constraints, and data types of a location payload. This choice ensures compatibility with a wide range of validation tools and programming languages.

While presented here as a single, comprehensive schema, the components are defined in a modular fashion within the `definitions` section. This allows implementers to use the schema as a single file or break it into smaller, interconnected files for easier maintenance.

#### Naming Conventions

To ensure consistency and interoperability across the ecosystem, the Location Protocol adopts `snake_case` as the canonical naming convention for all schema fields.

- **Core Protocol**: All core fields (e.g., `lp_version`, `location_type`) and natively supported extensions MUST use `snake_case`.
- **Custom Extensions**: While not strictly enforced for custom or user-defined schemas, the use of `snake_case` is STRONGLY RECOMMENDED to maintain stylistic alignment with the protocol.

#### JSON Schema

The following JSON Schema, written for JSON Schema Draft 07, defines the complete `LocationPayload` object. It includes base fields, location types, and composable fields, including the stamp fields. The schema uses an `$id` for unique identification and references internal definitions for modularity.

```json
--8<-- "schema.json"
```

### Validation Procedure

Validating a location payload ensures it conforms to the protocol's structural and semantic rules. The process involves the following steps:

!!! note
      The `srs` property MUST be an HTTP(S) URI (e.g., `http://www.opengis.net/def/crs/OGC/1.3/CRS84`) or a URN (e.g., `urn:ogc:def:crs:OGC:1.3:CRS84`). The schema rejects shorthand codes such as "EPSG:4326". See [Deprecation of legacy shorthand codes](../appendices/srs.md#deprecation-of-legacy-shorthand-codes).

1. **Select Schema**: Read `lp_version` from the payload and load the schema published for that version. Each released version of the specification has a Git tag `v<version>`, and its schema's `$id` is the schema file at that tag: `https://raw.githubusercontent.com/DecentralizedGeo/location-protocol-spec/refs/tags/v<lp_version>/json-schema/schema.json`. For example, a payload with `lp_version` `0.3.0` is validated against the schema whose `$id` names the tag `v0.3.0`.
2. **Choose a Validator**: Use a robust validation library that supports JSON Schema Draft 07, and let it select the draft from the schema's `$schema` keyword. Recommended tools include AJV for JavaScript/Node.js or equivalent validators for other languages.
3. **Perform Structural Validation**: Validate the payload against the loaded schema. This initial pass checks for:
    - Presence of all `required` fields.
    - Correct data types for each field (e.g., `string`, `number`, `object`).
    - Compliance with pattern constraints (e.g., the semantic version in `lp_version`, and the `pattern` that limits `srs` to an HTTP(S) URI or a URN).
    - Adherence to enumerations (e.g., the registered `location_type` values), or for a custom location type, the `<namespace>.<type>.v<major>` naming pattern.
4. **Perform Conditional Validation**: The schema uses `oneOf` to enforce that the structure of the `location` field matches the specified `location_type`. The validator will automatically handle this conditional logic. The `location` of a custom location type is not checked; its own definition sets its format.
5. **Handle Errors**: If validation fails, the validator will report a list of errors, typically including the path to the invalid field and a description of the issue. This feedback is crucial for debugging malformed payloads.

Schema validation checks the structure of a payload, not every rule of the formats it wraps, such as GeoJSON or WKT (see [Location Format Types](location-types.md)). Applications MAY check more.

While the protocol specifies the schema, it does not mandate specific validator configurations (e.g., strict mode). Implementers should choose settings appropriate for their application's requirements.

### Schema Evolution and Versioning

To ensure long-term stability and interoperability, the Location Protocol adheres to a strict versioning and evolution policy.

#### Semantic Versioning

The protocol uses the **Semantic Versioning (SemVer)** standard (`MAJOR.MINOR.PATCH`) to manage changes to the schema:

- **MAJOR** version (e.g., `2.0.0`) is incremented for breaking changes, such as removing a required field, changing a field's data type, or altering a required pattern in a non-backward-compatible way.
- **MINOR** version (e.g., `1.1.0`) is incremented for additive, backward-compatible changes, such as adding a new optional field or adding a new value to an `enum`.
- **PATCH** version (e.g., `1.0.1`) is incremented for non-breaking bug fixes or clarifications, such as correcting a typo in a field's `description`.

While the major version is `0`, the specification is in initial development, and, as [SemVer item 4](https://semver.org/spec/v2.0.0.html#spec-item-4) allows, a MINOR increment (e.g., `0.2.0` to `0.3.0`) may also contain breaking changes. A PATCH increment (e.g., `0.3.0` to `0.3.1`) may add, tighten or relax rules, provided that every payload, attestation and writer that conformed to the previous version still conforms. A record that claims `X.Y.Z` is judged by the latest released `X.Y.*` patch. Writers write the latest patch, and a reader that doesn't know `X.Y.Z` MAY validate it with the latest `X.Y` schema it knows. Every breaking change, and every rule that existing implementations must adopt, is listed with migration notes in the repository's [changelog](https://github.com/DecentralizedGeo/location-protocol-spec/blob/main/CHANGELOG.md). The rules above apply in full from `1.0.0`.

#### Extension Points

The schema is designed to be extensible. Custom, non-standard fields can be added within the optional `extensions` object. This allows for innovation and custom use cases without invalidating core protocol compliance.

#### Field Status: Experimental and Deprecated

To manage the lifecycle of schema fields, the following conventions are used:

- **Experimental Fields**: New, unstable fields may be introduced with a vendor prefix (e.g., `x_custom_field`) or within the `extensions` object to signal that they are subject to change.
- **Deprecated Fields**: When a field is planned for removal, it will be marked as deprecated in its `description`. The description names the version that removes it, and the changelog gives the migration path. A field deprecated during the 0.x series stays accepted in every 0.x version and is removed in `1.0.0`.

---

[:material-arrow-left: Back to Specification Overview](index.md){ .md-button .md-button--primary }
