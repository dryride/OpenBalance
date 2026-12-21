# Copyright 2026 O. Hofstätter (Mid Sweden University / FH Technikum Wien)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
OpenBalance - Ein umfassendes Framework zur Verarbeitung von Posturographie-Daten.
"""

from importlib.metadata import version, PackageNotFoundError

try:
    __version__ = version("openbalance")
except PackageNotFoundError:
    __version__ = "0.1.9"

# Zentrale Datenstrukturen für den Nutzer direkt importierbar machen
from .core.trial import Trial
from .core.session import Session