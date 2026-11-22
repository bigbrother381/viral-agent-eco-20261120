"""Production integration boundary. No owner is enrolled and no issuer is configured."""
from dataclasses import dataclass
from typing import Protocol
import time
from stop_lab import Blocked

@dataclass(frozen=True)
class OwnerAssertion:
    # Opaque signed bytes from a future authenticator, never a fixture confirmation.
    signed: bytes

@dataclass(frozen=True)
class VerifiedOwner:
    owner_id: str
    expires_utc: int
    nonce: str

class OwnerVerifier(Protocol):
    def verify_enrolled_owner(self, assertion: OwnerAssertion, *, action: str,
                              epoch: int, binding: dict) -> VerifiedOwner:
        """Verify enrollment, user presence and signature on every supplied binding field."""
        ...

def configured_verifier() -> OwnerVerifier:
    raise Blocked("Aucun authentificateur propriétaire enrôlé.")

def consume_real(db, assertion, action, epoch, binding):
    if type(assertion) is not OwnerAssertion or not assertion.signed or action!="ADMIT_REAL_GTA_TRIAL":
        raise Blocked("Autorisation propriétaire non vérifiée.")
    claims=configured_verifier().verify_enrolled_owner(assertion,action=action,epoch=epoch,binding=binding)
    if (not claims.owner_id or not claims.nonce or type(claims.expires_utc) is not int
            or time.time()>=claims.expires_utc):
        raise Blocked("Autorisation propriétaire invalide ou expirée.")
    if not db.execute("INSERT OR IGNORE INTO used_nonce VALUES (?)",("owner:"+claims.nonce,)).rowcount:
        raise Blocked("Autorisation propriétaire déjà consommée.")
    return claims.owner_id
