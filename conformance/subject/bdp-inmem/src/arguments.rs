//! Decode the call envelope before dispatch. A Value would already have lost duplicate names.
use bdp_primitives::{BdpError, Request};
use serde::de::{Error, MapAccess, Visitor};
use serde::{Deserialize, Deserializer};
use serde_json::{Map, Value};

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Envelope {
    #[serde(deserialize_with = "named")]
    arguments: Map<String, Value>,
    idempotency_key: String,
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

pub(super) fn decode(request: &Request) -> Result<Map<String, Value>, BdpError> {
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
    Ok(envelope.arguments)
}
