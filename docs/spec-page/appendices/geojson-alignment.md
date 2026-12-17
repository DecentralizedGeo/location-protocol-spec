## GeoJSON Alignment and Interoperability

The Location Protocol is designed for interoperability with established geospatial standards to ensure broad adoption and seamless integration into existing workflows. This document outlines how the protocol aligns with GeoJSON (RFC 7946) and leverages Spatial Reference System (SRS) identifiers like EPSG codes, providing clear guidance for developers working across both conventional and decentralized ecosystems. The protocol encapsulates standard formats, adding a layer of cryptographic verifiability without replacing the underlying data structures that developers already use.

### Standards Mapping

While the Location Protocol is a container for location information, its fields map logically to concepts within the GeoJSON standard. The primary goal is to carry GeoJSON data as a verifiable payload.

The table below illustrates the direct mapping between Location Protocol's core fields and their GeoJSON counterparts when `location_type` is set to `geojson-point`.

| Location Protocol Field | GeoJSON Equivalent | Description                                                                                                                                                                 |
| :---------------------- | :----------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `location_type`          | N/A                | A Location Protocol field that specifies the format of the `location` data. For a GeoJSON Point Object, this would be set to `geojson-point`.                                                    |
| `location`              | `geometry`         | The `location` field directly holds a standard GeoJSON `Geometry` object (e.g., Point, LineString, Polygon).                                                                |
| `srs`                   | `crs` (deprecated) | Specifies the Spatial Reference System. For GeoJSON, this SHOULD be `http://www.opengis.net/def/crs/OGC/1.3/CRS84` (WGS 84 with longitude/latitude order) to align with RFC 7946. |
| `composable-fields`     | `properties`       | Optional fields in the Location Protocol payload can be used to store the contents of the GeoJSON `properties` object, preserving all metadata associated with the feature. |

### Migration Guidance: GeoJSON to Location Protocol

Converting an existing GeoJSON `Feature` object into a Location Protocol payload is a straightforward process. This allows developers to wrap standard geospatial data in a verifiable, attestable format.

1. **Start with a GeoJSON Feature**: Begin with a standard GeoJSON `Feature` object, which contains `geometry` and `properties`.
2. **Initialize Location Protocol Payload**: Create a new Location Protocol payload structure.
3. **Set `location_type`**: Set the `location_type` field to the type matching the geometry (`"geojson-point"`, `"geojson-line"`, or `"geojson-polygon"`), or to `"geojson"` when converting features of mixed or unknown geometry type.
4. **Assign Geometry**: Copy the entire `geometry` object from the GeoJSON `Feature` into the `location` field of the protocol payload.
5. **Assign Properties**: Copy the `properties` object from the GeoJSON `Feature` into the `attributes` composable field as a JSON-encoded string in RFC 8785 form (see [Composable Fields](../specification/composable-fields.md)). For structured objects that should remain JSON objects, the `extensions` object is an alternative.
6. **Set Spatial Reference System (`srs`)**: Set the `srs` field to `"http://www.opengis.net/def/crs/OGC/1.3/CRS84"`. According to RFC 7946, GeoJSON coordinates are always in the World Geodetic System 1984 (WGS 84), and this URI specifically denotes WGS 84 with longitude, latitude coordinate order.

#### Example Conversion

This example demonstrates the transformation of a GeoJSON `Feature` into a Location Protocol payload.

**1. Original GeoJSON `Feature`**

```json
{
  "type": "Feature",
  "geometry": {
    "type": "Point",
    "coordinates": [-74.0445, 40.6892]
  },
  "properties": {
    "name": "Statue of Liberty",
    "type": "National Monument"
  }
}
```

**2. Resulting Location Protocol Payload**

```json
{
  "lp_version": "0.3.1",
  "srs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  "location_type": "geojson-point",
  "location": {
    "type": "Point",
    "coordinates": [-74.0445, 40.6892]
  },
  "attributes": "{\"name\":\"Statue of Liberty\",\"type\":\"National Monument\"}",
  "event_timestamp": 1750894560
}
```

#### Conversion Flow

The following diagram illustrates the migration workflow.

```mermaid
graph TD
    A[GeoJSON Feature] --> B{Extract geometry};
    A --> C{Extract properties};
    B --> D[LP 'location' field];
    C --> E[LP 'attributes' field];
    F[Set LP 'location_type' = 'geojson' or 'geojson-point' etc.] --> G{Construct Location Protocol Payload};
    D --> G;
    E --> G;
    H[Set LP 'srs' = 'http://www.opengis.net/def/crs/OGC/1.3/CRS84'] --> G;
```

### Interoperability Matrix

The Location Protocol's features are designed to map clearly onto capabilities defined in major geospatial standards.

| Location Protocol Feature                | GeoJSON (RFC 7946) | EPSG         |
| :--------------------------------------- | :----------------- | :----------- |
| **Base Fields** (`srs`, `location_type`)  | Partial Support    | Full Support |
| **Location Types** (`geojson-point`, etc.)     | Full Support       | N/A          |
| **Composable Fields** (`attributes`, etc.) | Full Support       | N/A          |

- **GeoJSON**: Fully supports encapsulating `geometry` and `properties` objects. The `crs` member was removed from the GeoJSON spec, but the Location Protocol's `srs` field provides explicit support for coordinate system definition.
- **EPSG**: Supported via the `srs` field, which identifies the coordinate reference system for any `location_type` that holds coordinates. For GeoJSON location types the `srs` does not change coordinate order; the `location_type` fixes it (see [Axis Order](../specification/location-types.md#axis-order)).

### Compatibility and Best Practices

When integrating the Location Protocol with systems that consume GeoJSON, adhere to the following notes to ensure compatibility.

- **Coordinate Order**: GeoJSON mandates a coordinate order of **longitude, latitude** for geographic coordinates. Payloads must conform to this order when `location_type` is a geojson based object.
- **Protocol as a Wrapper**: Remember that a Location Protocol payload is a _wrapper_ for geospatial data, not a replacement for it. The payload adds context, versioning, and verifiability around a standard data format like GeoJSON.

> **Note:** When specifying the SRS for GeoJSON alignment, always use a canonical OGC identifier — either the HTTP URI form (e.g., `http://www.opengis.net/def/crs/OGC/1.3/CRS84`) or the equivalent URN form (e.g., `urn:ogc:def:crs:OGC:1.3:CRS84`). Shorthand codes like "EPSG:4326" are not valid `srs` values. See [Deprecation of legacy shorthand codes](srs.md#deprecation-of-legacy-shorthand-codes) and [CRS Identifiers: URIs and URNs](srs.md#crs-identifiers-uris-and-urns).

[:material-arrow-left: Back to Appendices Overview](index.md){ .md-button .md-button--primary }
