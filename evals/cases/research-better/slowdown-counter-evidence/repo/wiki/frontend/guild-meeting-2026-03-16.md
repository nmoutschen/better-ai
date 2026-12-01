# Frontend guild meeting, 16 March

Author: Frontend guild
Date: 2026-03-16

- Checkout page speed: the field data shows the largest contentful paint at the 75th percentile rose on 2 March, two days before release 26.3 and the CDN switch.
- On 2 March the support team added the live chat widget to every page, outside the release. Its script is 900 KB and loads before the checkout page's main image.
- Lab test on the checkout page: new CDN with the chat widget blocked, 2.0 s; old CDN with the chat widget loaded, 3.3 s. The CDN switch itself costs about 0.1 s.
- Action: ask the support team to load the chat widget after the page. Nobody has updated the page-speed page yet.
