# Organization markup for the home page

## https://adaptionlabs.ai/

**Before**

```
{
  "@context": "https://schema.org",
  "@type": "Organization",
  "name": "Adaption",
  "url": "https://adaptionlabs.ai",
  "logo": "https://adaptionlabs.ai/opengraph-image.jpg",
  "description": "Adaption is building adaptive AI that continuously learns. Efficient, evolving AI for any industry or language.",
  "foundingDate": "2025",
  "sameAs": [
    "https://x.com/adaption_ai",
    "https://www.linkedin.com/company/adaption-labs"
  ],
  "founder": [
    {
      "@type": "Person",
      "name": "Sara Hooker",
      "jobTitle": "Co-founder and CEO",
      "sameAs": "https://www.linkedin.com/in/sararosehooker/"
    },
    {
      "@type": "Person",
      "name": "Sudip Roy",
      "jobTitle": "Co-founder and CTO",
      "sameAs": "https://www.linkedin.com/in/sudip-roy-81a23b15/"
    }
  ],
  "contactPoint": {
    "@type": "ContactPoint",
    "email": "info@adaptionlabs.ai",
    "contactType": "customer support"
  }
}
```

**After**

```
{
  "@context": "https://schema.org",
  "@type": "Organization",
  "name": "Adaption",
  "url": "https://adaptionlabs.ai/",
  "description": "Adaption is a full-stack platform for custom model development, dataset optimization, and continuous learning.",
  "founder": [
    {
      "@type": "Person",
      "name": "Sara Hooker"
    },
    {
      "@type": "Person",
      "name": "Sudip Roy"
    }
  ],
  "sameAs": [
    "https://x.com/adaption_ai",
    "https://www.linkedin.com/company/adaption-labs",
    "https://www.youtube.com/@Adaption-AI",
    "https://discord.gg/sHhG8kwVav"
  ]
}
```
