//! Decode the call envelope before dispatch. A Value would already have lost duplicate names.
use bdp_primitives::{BdpError, Request};
use serde::de::{Error, MapAccess, Visitor};
use serde::{Deserialize, Deserializer};
use serde_json::{Map, Value};

#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct Envelope {
    #[serde(deserialize_with = "named")]
    arguments: Map<String, Value>,
    idempotency_key: String,
    // Parent ID and metadata are opaque to the fixture operations. Validate their
    // wire shapes without passing them through as named arguments.
    #[serde(default, rename = "calledBy")]
    _called_by: String,
    #[serde(default = "new_cause")]
    caused_by: String,
    #[serde(default, rename = "metadata")]
    _metadata: std::collections::HashMap<String, Value>,
    #[serde(default = "empty_provenance")]
    provenance: Value,
}

// The correlation token crosses every call unchanged. Only an initiator mints one.
fn new_cause() -> String {
    format!("inmem-cause-{}", uuid::Uuid::new_v4())
}

fn empty_provenance() -> Value {
    Value::Object(Map::new())
}

// [caller-provenance-closed-input] applies recursively to the principal records,
// but the contents of metadata are caller data and remain open.
fn valid_provenance(value: &Value) -> bool {
    value.as_object().is_some_and(|fields| {
        fields.iter().all(|(name, value)| match name.as_str() {
            "principals" => value.as_array().is_some_and(|list| list.iter().all(valid_principal)),
            "message" => value.is_string(),
            "metadata" => value.is_object(),
            _ => false,
        })
    })
}

fn valid_principal(value: &Value) -> bool {
    let Some(fields) = value.as_object() else { return false };
    fields.contains_key("id") && fields.iter().all(|(name, value)| match name.as_str() {
        "id" => value.as_str().is_some_and(|id| fluent_uri::Uri::parse(id).is_ok()),
        "displayName" => value.is_string(),
        "roles" => value.as_array().is_some_and(|roles| roles.iter().all(Value::is_string)),
        _ => false,
    })
}

fn named<'de, D: Deserializer<'de>>(decoder: D) -> Result<Map<String, Value>, D::Error> {
    struct Named;
    impl<'de> Visitor<'de> for Named {
        type Value = Map<String, Value>;

        fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("an object keyed by parameter name")
        }

        fn visit_map<A: MapAccess<'de>>(self, mut input: A) -> Result<Self::Value, A::Error> {
            let mut args = Map::new();
            while let Some(name) = input.next_key::<String>()? {
                if args.contains_key(&name) {
                    return Err(A::Error::custom("duplicate argument name"));
                }
                args.insert(name, input.next_value()?);
            }
            Ok(args)
        }
    }
    decoder.deserialize_map(Named)
}

pub(super) fn decode(request: &Request) -> Result<(Map<String, Value>, String), BdpError> {
    let bytes = &request.0 .0;
    // Derived struct decoders also accept positional tuples. Only an object is a Request.
    if bytes.iter().find(|b| !b.is_ascii_whitespace()) != Some(&b'{') {
        return Err(BdpError::Unprocessable("expected a call request object".into()));
    }
    let envelope: Envelope = serde_json::from_slice(bytes)
        .map_err(|e| BdpError::Unprocessable(format!("invalid call request: {e}")))?;
    let key = envelope.idempotency_key;
    if !(1..=256).contains(&key.len())
        || !key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
    {
        return Err(BdpError::InvalidParameter {
            capability: "idempotencyKey".into(),
            detail: "invalid idempotency key".into(),
        });
    }
    if !valid_provenance(&envelope.provenance) {
        return Err(BdpError::InvalidParameter {
            capability: "provenance".into(),
            detail: "expected caller provenance with caller-assertable fields only".into(),
        });
    }
    Ok((envelope.arguments, envelope.caused_by))
}
