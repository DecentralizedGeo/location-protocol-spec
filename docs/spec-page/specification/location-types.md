## Location Format Types

The Location Protocol is designed for flexibility, allowing location data to be represented in various formats. The `location_type` field is a mandatory string in the base data model that specifies the format of the data contained within the `location` field. This identifier is essential for interoperability, ensuring that any consuming application can correctly interpret the spatial information.

While the protocol is "extensible by design" to support custom formats, a standardized naming convention is proposed to ensure consistency, prevent collisions, and support versioning.

### Standardized Naming Convention

To support a scalable and interoperable registry of location types, all new and standardized identifiers should follow a consistent naming convention. This structure clearly distinguishes between core protocol types and community-provided extensions, and it incorporates versioning to manage changes over time.

The recommended pattern is:
`<namespace>.<type>.v<major>`

- **Namespace**: A prefix indicating the origin and stability of the type.
  - `lp`: Reserved for core types officially maintained and guaranteed by the Location Protocol.
  - `community`: Used for experimental or specialized types submitted by the community for broader use.
- **Type**: A descriptive, lowercase string identifying the data format (e.g., `coordinate-decimal+lon-lat`, `geojson-point`).
- **v<major>**: A major version number, prefixed with `v`, to denote the revision of the type's specification. This is incremented only for backward-incompatible changes.

### Location Type Registry

The current implementation uses simple, unversioned string identifiers for `location_type`. A formal registry is in development to standardize these types and manage future extensions. The following table lists the currently supported types and their proposed standardized identifiers for future releases.

| Supported Location Types    | Description                                                                                                                                          |
| :-------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------- |
| `coordinate-decimal+lon-lat`        | A pair of decimal degree coordinates, always longitude then latitude (see [Axis Order](#axis-order)). |
| `coordinate-decimal+lat-lon`        | A pair of decimal degree coordinates, always latitude then longitude (see [Axis Order](#axis-order)). |
| `geojson`                 | Any supported GeoJSON Geometry object (`Point`, `LineString`, or `Polygon`). The geometry's own `type` member identifies its shape. |
| `geojson-point`           | A GeoJSON Point object representing a single geographic location.                                                                                   |
| `geojson-line`            | A GeoJSON LineString object representing a linear geographic feature as an array of two or more positions.                                                                                 |
| `geojson-polygon`         | A GeoJSON Polygon object representing a geographic boundary or area. The first and last positions are equivalent, and they MUST contain identical values; their representation SHOULD also be identical. |
| `h3`                        | An H3 geospatial index representing a hexagonal cell.                                                                                                |
| `geohash`                   | A Geohash string representing a geographic bounding box.                                                                                             |
| `wkt`                       | A Well-Known Text (WKT) representation of a geometric object, read in the axis order its `srs` defines (see [Axis Order](#axis-order)). |
| `address`                   | A standard mailing or street address.                                                                                                                |
| `scaledCoordinates`         | A scaled integer representation of coordinate pairs, representing points, lines, or polygons. `x` is always longitude or easting (see [Axis Order](#axis-order)). |

!!! note
    All geojson location types must conform to the GeoJSON specification defined in [RFC 7946](https://datatracker.ietf.org/doc/html/rfc7946).

`geojson` and the shape-specific types (`geojson-point`, `geojson-line`, `geojson-polygon`) are equally valid. Use a shape-specific type when consumers should be able to filter by shape without reading `location`. Use `geojson` when the shape varies or is decided at runtime. For `geojson`, validators MUST read the geometry's `type` member and validate `location` against that geometry type.

### Axis Order

Which coordinate comes first depends on the location type. Most types fix their own order. `wkt` takes its order from the `srs`. `h3`, `geohash` and `address` values hold no coordinates, so the `srs` does not affect how they are read.

**Types that fix their order.** For the `coordinate-decimal` types, all geojson location types and `scaledCoordinates`, the `srs` does not change coordinate order:

- `coordinate-decimal+lon-lat` MUST list longitude, then latitude, in decimal degrees.
- `coordinate-decimal+lat-lon` MUST list latitude, then longitude, in decimal degrees.
- All geojson location types MUST list the x coordinate first: longitude, then latitude, or for a projected SRS, easting, then northing. This follows [RFC 7946 §3.1.1](https://datatracker.ietf.org/doc/html/rfc7946#section-3.1.1).
- A `scaledCoordinates` value names its members instead of ordering them. `x` MUST hold the longitude, or for a projected SRS the easting; `y` MUST hold the latitude, or the northing. This holds whatever the axis order of the `srs`.
- Payloads using `coordinate-decimal+lon-lat` or a geojson location type SHOULD declare the CRS84 identifier (`http://www.opengis.net/def/crs/OGC/1.3/CRS84` or its URN form). It is WGS 84 with longitude/latitude axis order, so the declared `srs` matches the coordinates.
- Payloads using `coordinate-decimal+lat-lon` SHOULD declare the EPSG:4326 identifier (`http://www.opengis.net/def/crs/EPSG/0/4326` or its URN form). It is WGS 84 with latitude/longitude axis order, so the declared `srs` matches the coordinates.
- If the authority axis order of the declared `srs` differs from the order the type fixes (for example, EPSG:4326, which puts latitude first, with a geojson type, or CRS84 with `coordinate-decimal+lat-lon`), parsers MUST read the coordinates in the type's order and SHOULD report a warning. They MUST NOT reorder the coordinates to match the `srs`.
- A `coordinate-decimal` value is always in degrees. If the declared `srs` is projected, it contradicts the type, and parsers SHOULD report a warning.

**`wkt`.** A WKT value carries no axis order of its own, so it is read in the axis order its `srs` defines:

- Under EPSG:4326, in any of its forms: latitude, then longitude.
- Under CRS84, in any of its forms: longitude, then latitude.
- Under a projected `srs`: the order its authority defines, for example easting, then northing, for EPSG:3857 and the WGS 84 UTM zones.

**`h3`, `geohash` and `address`.** These values hold no coordinates, so the `srs` does not change how they are read:

- An `h3` or `geohash` value names a cell of a grid that its encoding ties to WGS 84 latitude and longitude. It identifies the same cell whatever the `srs` says.
- An `address` value is text and has no reference system.
- The `srs` field is still required. Payloads using these types SHOULD declare the CRS84 identifier (`http://www.opengis.net/def/crs/OGC/1.3/CRS84` or its URN form).
- Parsers MUST NOT use the `srs` to interpret, transform or reorder these values. Any value that is valid for the `srs` field is acceptable with these types, and parsers MUST NOT reject a payload because that value is not a WGS 84 identifier.
- Parsers MAY report a warning when one of these types declares an `srs` that is not a WGS 84 geographic one, such as a projected `srs` with an `h3` value. It is likely a mistake by the writer, but it does not change how the value is read.
- A geometry derived from an `h3` or `geohash` cell, such as its boundary, is in WGS 84 whatever the `srs` says.

A consumer may store or serve coordinates in one fixed order, such as longitude first, after reading them. That reorders the stored result, not how the value is read.


### Usage Examples

The following examples demonstrate how to structure a Location Protocol payload for different location types, using the current, unversioned identifiers.

#### `coordinate-decimal+lon-lat`

Represents a single geographic point using decimal degrees.

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "coordinate-decimal+lon-lat",
  "location": [-103.771556, 44.967243]
}
```

#### `coordinate-decimal+lat-lon`

Represents a single geographic point using decimal degrees, latitude first. This is the same point as the example above.

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/EPSG/0/4326",
  "location_type": "coordinate-decimal+lat-lon",
  "location": [44.967243, -103.771556]
}
```

#### `geojson`

Represents any supported GeoJSON geometry. The geometry's `type` member (here, `Point`) determines how `location` is validated.

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  }
}
```

#### `geojson-point`

Represents a single geographic point using a GeoJSON Point object.

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-103.771556, 44.967243]
  }
}
```

#### `geojson-line`

Represents a linear geographic feature using a GeoJSON LineString object.

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-line",
  "location": {
    "type": "LineString",
    "coordinates": [
      [-103.771556, 44.967243],
      [-103.761556, 44.977243]
    ]
  }
}
```

#### `geojson-polygon`

Represents a geographic boundary or area using a GeoJSON Polygon object.

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-polygon",
  "location": {
    "type": "Polygon",
    "coordinates": [
      [
        [-103.771556, 44.967243],
        [-103.771556, 44.977243],
        [-103.761556, 44.977243],
        [-103.761556, 44.967243],
        [-103.771556, 44.967243]
      ]
    ]
  }
}
```

#### `h3`

Represents a hexagonal cell of the H3 grid by its index. The `srs` does not change which cell the index names (see [Axis Order](#axis-order)).

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "h3",
  "location": "8928308280fffff"
}
```

#### `geohash`

Represents a rectangular cell by its Geohash string. As with `h3`, the `srs` does not change which cell it names.

```json
{
  "lp_version": "1.0.0",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geohash",
  "location": "9q8yyk8ytpxr"
}
```

### Extensibility and Versioning

The protocol's extensibility allows developers to define and use custom location types for specific use cases. However, for broad interoperability, it is highly recommended to register new types.

**Proposing a New Type**

1. **Proposal**: Contributors can propose new types by submitting a request to the protocol's governance body, typically via a GitHub repository.
2. **Definition**: The proposal must include a detailed description of the format, validation rules, a clear use case, and a requested identifier under the `community` namespace (e.g., `community.my-custom-type.v1`).
3. **Review**: The proposal undergoes a community review. Once accepted, it is added to the official registry.

**Backward Compatibility**
The version number in the standardized identifier is crucial for managing changes. Any modification to a type's format that is not backward-compatible requires incrementing the major version number. Applications should be designed to handle specific versions and gracefully manage payloads with unsupported `location_type` identifiers to prevent data misinterpretation.

---

[:material-arrow-left: Back to Specification Overview](index.md){ .md-button .md-button--primary }
