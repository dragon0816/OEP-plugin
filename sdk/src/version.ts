// SDK and host contract versions. See docs/host-compatibility.md for the bump rules.

/** Version of the @oep/plugin-sdk package (tools, types and templates). */
export const sdkVersion = '0.2.0';

/**
 * Version of the host contract the SDK encodes: manifest rules, archive format, page format and RPC surface.
 * MAJOR: a package that validated before can be rejected now, or an RPC method changes incompatibly.
 * MINOR: the host accepts something new (a field, enum value, RPC method) and old packages still pass.
 * PATCH: wording, reasons or documentation only; acceptance is unchanged.
 */
export const contractVersion = '1.1.0';

/** OEP releases whose plugin host matches this contract. Templates use this as their oepCompatibility. */
export const hostCompatibility = '>=1.0.37 <2.0.0';

/** The manifest format string this contract covers. */
export const hostFormat = 'oep.plugin/v1';
