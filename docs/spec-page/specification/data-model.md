## Base Data Model Specification

Every Location Protocol payload must be a JSON object containing a set of required base fields that provide essential context for interpreting the location data. These fields ensure that any compliant system can correctly parse and understand the payload's structure, coordinate system, and specification version.

### Field Definitions and Constraints

The base data model consists of four required fields: `lp_version`, `srs`, `location_type`, and `location`. Implementations must ensure these fields are present and valid in every Location Protocol payload.

**`lp_version`**

- **Description**: A string that identifies the version of the Location Protocol specification to which the payload conforms. This ensures parsers can apply the correct rules for validation and interpretation. The field name uses snake_case and is namespaced with `lp_` to avoid conflicts when Location Protocol payloads are embedded within other specifications (e.g., STAC Items).
- **Type**: `string`
- **Constraints**:
    - This field is **required**.
    - The value MUST be a [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html) version: `major.minor.patch`, optionally followed by a pre-release suffix (e.g., "1.2.0" or "1.2.0-rc.1"). Numeric parts have no leading zeros. Build metadata (`+…`) is not allowed.
    - The value is the version of this specification that the payload follows, including any pre-release suffix of a release candidate.
    - Validators use it to select the schema for that version (see [Validation Procedure](schemas.md#validation-procedure)).

**`srs`**

- **Description**: A canonical OGC identifier specifying the Spatial Reference System (SRS) used for the coordinate values within the `location` field. Using a resolvable, machine-readable identifier is critical for unambiguous spatial interpretation and interoperability.
- **Type**: `string`
- **Constraints**:
    - This field is **required**, including for location types that hold no coordinates (`h3`, `geohash` and `address`). The `srs` never changes coordinate order, which the `location_type` fixes. See [Axis Order](location-types.md#axis-order).
    - The value MUST be a valid HTTP(S) URI or URN, with the scheme (`http`, `https` or `urn`) written in lower case. The schema rejects other URI schemes and upper-case forms such as `URN:` or `HTTP://`.
    - The value SHOULD use one of the two canonical OGC forms — both are accepted and equivalent:
        - **HTTP URI**: `http://www.opengis.net/def/crs/{authority}/{version}/{code}`
            - `http://www.opengis.net/def/crs/EPSG/0/4326` for WGS 84 with latitude/longitude order.
            - `http://www.opengis.net/def/crs/OGC/1.3/CRS84` for WGS 84 with longitude/latitude order.
        - **URN**: `urn:ogc:def:crs:{authority}:{version}:{code}`
            - `urn:ogc:def:crs:EPSG::4326` for WGS 84 with latitude/longitude order.
            - `urn:ogc:def:crs:OGC:1.3:CRS84` for WGS 84 with longitude/latitude order.

        See [CRS Identifiers: URIs and URNs](../appendices/srs.md#crs-identifiers-uris-and-urns) for the full pattern definitions and a shorthand-to-canonical mapping table.

    - Any other HTTP(S) URI or URN is valid when it identifies a published definition of the reference system, so that a consumer can find out what the coordinates mean. That definition SHOULD be [WKT2](https://docs.ogc.org/is/18-010r7/18-010r7.html) (ISO 19162:2019, OGC 18-010r7) or [PROJJSON](https://proj.org/en/latest/specifications/projjson.html). See [Reference Systems Outside the OGC Registry](../appendices/srs.md#reference-systems-outside-the-ogc-registry).

!!! note
    Shorthand codes such as "EPSG:4326" are not valid `srs` values; the schema rejects them. See [Deprecation of legacy shorthand codes](../appendices/srs.md#deprecation-of-legacy-shorthand-codes).

**`location_type`**

- **Description**: A string that defines the format of the data contained in the `location` field. This acts as a schema identifier, informing the consumer how to parse the `location` data.
- **Type**: `string`
- **Constraints**:
    - This field is **required**.
    - The value MUST be a type from the [Location Type Registry](location-types.md#location-type-registry) (e.g., `geojson-point`, `h3`, `coordinate-decimal+lon-lat`), or a custom type named `<namespace>.<type>.v<major>` whose published definition says how to read `location`. See [Extensibility and Versioning](location-types.md#extensibility-and-versioning).

**`location`**

- **Description**: The field containing the core spatial data. The structure of this field is determined by the value of `location_type`.
- **Type**: `string | number[] | object`
- **Constraints**:
    - This field is **required**.
    - The data structure MUST be valid according to the format specified by `location_type`. For example, if `location_type` is `geojson`, this field must contain a GeoJSON `Point`, `LineString`, or `Polygon` geometry object as defined in RFC 7946.
    - Coordinate order comes from `location_type`, never from `srs`. See [Axis Order](location-types.md#axis-order).

### Schema Definitions

The formal structure of the base data model is defined below in both JSON formats.

**JSON Schema**
This schema can be used for programmatic validation of Location Protocol payloads.

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "Location Protocol Base Payload",
  "description": "The base structure for a Location Protocol payload.",
  "type": "object",
  "properties": {
    "lp_version": {
      "description": "The specification version (e.g., '0.3.1').",
      "type": "string",
      "pattern": "^(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)(-(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)(\\.(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?(?![\\s\\S])"
    },
    "srs": {
      "description": "The Spatial Reference System identifier. Accepts either the OGC HTTP URI form (e.g., 'http://www.opengis.net/def/crs/EPSG/0/4326') or the equivalent URN form (e.g., 'urn:ogc:def:crs:EPSG::4326').",
      "type": "string",
      "pattern": "^(https?://\\S+|urn:[A-Za-z0-9][A-Za-z0-9-]{0,30}[A-Za-z0-9]:\\S+)(?![\\s\\S])"
    },
    "location_type": {
      "description": "The format of the 'location' field: a type from the Location Type Registry, or a custom type named <namespace>.<type>.v<major>.",
      "type": "string"
    },
    "location": {
      "description": "The spatial data, whose structure is defined by 'location_type'."
    }
  },
  "required": ["lp_version", "srs", "location_type", "location"]
}
```

### Validation Rules and Flow

Validation is a sequential process. An implementation must check for the presence and syntactic validity of all required base fields before proceeding to semantic validation (i.e., checking if the `location` data matches the `location_type`).

**Validation Checks**

- The payload MUST be a valid JSON object.
- The `lp_version` field MUST be present and its value MUST be a `major.minor.patch` semantic version, with an optional pre-release suffix and no build metadata.
- The `srs` field MUST be present and contain a valid HTTP(S) URI or URN, with the scheme in lower case.
- The `location_type` field MUST be present and contain a non-empty string.
- The `location` field MUST be present.
- The value of the `location` field MUST validate against the schema defined for the given `location_type`.

**Validation Flowchart**
The following diagram illustrates the validation sequence for the base fields.

```mermaid
graph TD
    A[Start: Receive Payload] --> B{Is payload a valid JSON object?};
    B -- Yes --> C{Are all required base fields present?};
    B -- No --> Z[Fail: Invalid JSON];
    C -- No --> Y[Fail: Missing Required Field];
    C -- Yes --> D{Is 'lp_version' format valid?};
    D -- No --> X[Fail: Invalid lp_version];
    D -- Yes --> S{Is 'srs' a URI or URN?};
    S -- No --> U[Fail: Invalid srs];
    S -- Yes --> E{Is 'location' data valid for 'location_type'?};
    E -- No --> W[Fail: Mismatched Location Data];
    E -- Yes --> V[Success: Base Fields Valid];

    subgraph Base Field Checks
        C
        D
        S
    end

    subgraph Semantic Check
        E
    end
```

### Payload Examples

**Valid Payload**
This example shows a correctly formatted payload using the `geojson-point` location type.

```json
{
  "lp_version": "0.3.1",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  }
}
```

**Valid Payload (URN form)**
The `srs` field may equivalently use the OGC URN scheme. Implementations MUST accept either form. See [CRS Identifiers: URIs and URNs](../appendices/srs.md#crs-identifiers-uris-and-urns) for the canonical patterns.

```json
{
  "lp_version": "0.3.1",
  "srs": "urn:ogc:def:crs:OGC:1.3:CRS84",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  }
}
```

**Invalid Payloads**
These examples demonstrate common validation errors.

```json
// Invalid: Missing the required 'srs' field.
{
  "lp_version": "0.3.1",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  }
}
```

```json
// Invalid: 'lp_version' does not match the required pattern.
{
  "lp_version": "v1",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  }
}
```

```json
// Invalid: 'location' data (an array) does not match the 'geojson-point' location_type (expects an object).
{
  "lp_version": "0.3.1",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-point",
  "location": [-103.771556, 44.967243]
}
```

---

[:material-arrow-left: Back to Specification Overview](index.md){ .md-button .md-button--primary }
