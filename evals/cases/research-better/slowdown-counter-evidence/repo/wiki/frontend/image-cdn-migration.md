# Image CDN migration

Author: Frontend guild
Date: 2026-03-05

Release 26.3 moved product and checkout images to the new image CDN on 2026-03-04.

Images now load from a new domain, so a first visit opens one more connection before the first image arrives.

We expect the new CDN to be faster once its cache is warm, but the first weeks may be slower.
