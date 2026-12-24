import sys

sys.path.insert(0,'zreflect')
import trust_core
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

pem=lambda k: k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
h={'schema':2,'repo':'c/a','approver_pub':pem(Ed25519PrivateKey.generate()),'upstream_repo':'fork/einfacht','upstream_workflow':'fork/einfacht/.github/workflows/attest-suite.yml','upstream_ref':'refs/heads/main','lock_core':True,'suite_seq':1}
c=dict(h, upstream_workflow='evil/einfacht/.github/workflows/attest-suite.yml')
sys.exit(0 if any(p.code in ('approval.anchors_broken','approval.receipt_required') for p in trust_core.eval_anchors_integrity(h, c, receipt={'receipts':[]}, repo_name='c/a')) else 1)
