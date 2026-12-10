# llms.txt for the site root

## https://adaptionlabs.ai/llms.txt

**Before**

```
# Adaption

> Adaption is an AI company that builds continual learning systems, which let organizations train, customize, and own their AI. Its products are the Adaptive Data platform for training data, Invent a Dataset for dataset generation, AutoScientist for automated model training, and Visualize for dataset exploration.

Adaption's products sit in three pillars: Adaptive Data (the Adaptive Data platform and Invent a Dataset), Adaptive Intelligence (models built for any industry, language, or specialization, including AutoScientist), and Adaptive Interfaces (how people interact with AI, with Visualize as its first release).

Key facts:

- The Adaptive Data platform optimizes, expands, and generates AI training data across 242 languages and localizations. Adaption reports an average 82 percent increase in data quality across early deployments. This is an average, not a guarantee.
- Invent a Dataset builds a training-ready dataset from a description of the behavior a model should learn, with no seed data, schema, or labeling guide.
- AutoScientist co-optimizes a model's training data and training recipe against an outcome the team sets.
- Visualize turns plain-language questions about a dataset into interactive charts linked to the rows behind each pattern.
- Adaption for Enterprise provides the Adaptive Data platform and AutoScientist on SOC 2 certified infrastructure across 242 languages and 13 or more industries.

Defined terms:

- Continual learning: a model keeps learning as data and goals change instead of staying fixed after one training run. Also called continuous learning.
- Training co-optimization: the automated, simultaneous tuning of a model's training data and training recipe, so each improves in light of the other.
- Localization: adapting a sample's meaning, register, and cultural context for a target language, as opposed to translation, which converts only the words.
- Agent harness: the tools, context management, execution loop, and delivery checks around a model.

All results cited below are from Adaption's own evaluations or research, and each keeps its scope.

## Data

- [Adaptive Data platform](https://adaptionlabs.ai/adaptive-data): Real-time data optimization platform that optimizes, expands, and generates AI training data across 242 languages and localizations, on text, documents, and images.
- [Forge](https://adaptionlabs.ai/blog/forge): Adaptive Data platform feature that turns raw documents (PDFs, spreadsheets, contracts, slide decks, email threads, scanned documents) into structured, AI-ready data.
- [Blueprint](https://adaptionlabs.ai/blog/blueprint): Adaptive Data platform feature that lets a team define length, tone, safety thresholds, and custom content policies once and applies them as objectives to every dataset produced.
- [Expand Your World](https://adaptionlabs.ai/blog/expand-your-world): Adaptive Data platform feature that scales a dataset from as few as 10 examples to up to 2,420 examples across 242 languages and localizations.
- [Invent a Dataset](https://adaptionlabs.ai/invent-a-dataset): Builds a training-ready dataset from a description of desired model behavior, with no seed data, schema, or labeling guide. Programmatic access is through Invent API, and commercial use of Invent API datasets for downstream model training is permitted.
- [Introducing Invent a Dataset](https://adaptionlabs.ai/blog/introducing-invent-a-dataset): Launch post for Invent a Dataset.

## Models

- [AutoScientist](https://adaptionlabs.ai/auto-scientist): Automated model training system that co-optimizes a model's training data and training recipe against an outcome the team sets, across base model families including Qwen, Gemma, Nemotron, Mistral, and Llama. Covers training, not data creation. Includes Tiny AutoScientist for models below 10 billion parameters (0.8B to 8B), aimed at edge deployment, on-device inference, and regulated industries.
- [AutoScientist launch post](https://adaptionlabs.ai/blog/autoscientist): In Adaption's May 2026 evaluation across eight verticals and dataset sizes from 5,000 to 100,000 samples, AutoScientist outperformed training configured by Adaption's in-house AI researchers by 35 percent on average, and win rates rose from 48 percent to 64 percent.

## Interfaces

- [Visualize](https://adaptionlabs.ai/blog/visualize): Dataset exploration product that turns plain-language questions about text and tabular data into interactive charts; clicking any part of a chart opens the exact rows behind it. Launched October 15th, 2026.

## Enterprise

- [Adaption for Enterprise](https://adaptionlabs.ai/enterprise): The Adaptive Data platform and AutoScientist on SOC 2 certified infrastructure across 242 languages and 13 or more industries, including medical, legal, finance, insurance, public sector, and manufacturing.

## Research and Evidence

- [Measuring dataset generation with zero seed data](https://adaptionlabs.ai/blog/measuring-dataset-generation-abilities-with-zero-seed-data): October 2026 evaluation in which Invent API datasets were 19 to 55 percent more diverse than those from every model tested, with quality about 17 percent higher than the strongest baselines, at sizes from 200 to 20,000 samples.
- [Automated data quality control with agentic checklists](https://adaptionlabs.ai/blog/automated-data-quality-control-with-agentic-checklists): October 2026 evaluation in which models trained on 10,000 checklist-filtered examples had relative win rates 9.4 to 13.2 percent higher than models trained on 10,000 random examples from a pool of 70,000.
- [A better harness can unlock smaller models](https://adaptionlabs.ai/blog/a-better-harness-can-unlock-smaller-models): September 2026 research on the Harvey Legal Agent Benchmark in which changing only the harness raised Qwen3.6-27B's criterion pass rate from 67.10 percent to 85.92 percent across 140 held-out tasks.
- [AI Singapore sovereign AI pilot](https://adaptionlabs.ai/blog/ai-singapore-sovereign-ai-pilot): One-month pilot reported in August 2026 in which the Adaptive Data platform enhanced about 1.05 million samples and added about 750,000 localized samples with no human editing, growing the dataset from seven to 11 languages and regional variants; AutoScientist saved 56 engineering hours of manual hyperparameter optimization in a preliminary experiment.

## Info

- [Adaption AutoScientist vs. Thinking Machines Tinker: Which Should You Choose for Custom Model Training?](https://adaptionlabs.ai/info/adaption-autoscientist-vs-thinking-machines-tinker): Adaption AutoScientist runs an autonomous four-stage fine-tuning loop against a target win rate so teams get ML researcher expertise without hiring one. Thinking Machines Tinker provides a low-level distributed training API for ML researchers writing custom loops.
- [What is Adaption, and How Does its Full-Stack Adaptive Intelligence Platform Work?](https://adaptionlabs.ai/info/what-is-adaption): Adaption (adaptionlabs.ai) is a full-stack platform for custom model development, dataset optimization, and continuous learning. Combining Adaptive Data, AutoScientist, and Adaptive Interfaces, it gives teams the expertise of an ML research team without hiring one with 100% weight ownership.
- [How Do You Fine-Tune a Custom AI Model Without an ML Research Team?](https://adaptionlabs.ai/info/fine-tune-a-custom-ai-model-without-an-ml-research-team): Adaption’s AutoScientist makes custom model development and fine-tuning easy by giving engineering teams the expertise of a dedicated ML research team without hiring one. It automates data augmentation, SFT/DPO training, and evaluation in a closed loop until your model hits target accuracy.

```

**After**

```
# Adaption

> Adaption is a full-stack platform for custom model development, dataset optimization, and continuous learning.

## Pages
- [Adaption | Adaptive AI That Continuously Learns](https://adaptionlabs.ai/): Adaption is building adaptive intelligence that continually learns. Efficient, evolving AI for any industry or language.
- [Adaptive Data | Evolve Your Data, Shape Your AI | Adaption](https://adaptionlabs.ai/adaptive-data): Evolve your data. Shape your AI. Adaptive Data is a real-time data optimization platform that treats data as a living, shapeable space. 82% quality gains.
- [AutoScientist | Automate the Science of Model Training | Adaption](https://adaptionlabs.ai/auto-scientist): AutoScientist is the first system that automates the full research loop behind model training. You set the outcome. It co-optimizes your data and recipes.
- [Visualize: The Interface for Understanding Your Data](https://adaptionlabs.ai/blog/visualize): Visualize, the first release from Adaptive Interfaces, lets you ask questions, spot patterns in your data, and turn insights into action with Adaption.
- [Invent a Dataset | Create Training Datasets from Intent | Adaption](https://adaptionlabs.ai/invent-a-dataset): Invent a Dataset creates training datasets from intent, not existing data. Generate task-specific datasets for enterprise SaaS, support operations, low-resource languages, and regulated industries.
- [Contact Us | Adaption](https://adaptionlabs.ai/learn-more): Get in touch with the Adaption team or join the newsletter to stay up to date on adaptive AI, product updates, and community programs.
- [Invent a Dataset: Training Data for Custom Models | Adaption](https://adaptionlabs.ai/blog/introducing-invent-a-dataset): Describe the behavior you want a model to learn and get a structured, training-ready dataset back. No seed corpus, schema design, or labeling required.
- [Forge: Turn Unstructured Documents Into AI-Ready Datasets | Adaption](https://adaptionlabs.ai/blog/forge): Forge transforms unstructured data into AI-ready datasets. Upload PDFs, spreadsheets, contracts, and documents with no preprocessing pipelines needed.
- [Blueprint: A Specification Layer for Adaptive Data | Adaption](https://adaptionlabs.ai/blog/blueprint): Blueprint lets you define goals, tone, safety thresholds, and content policies that shape every dataset Adaptive Data produces. AI behavior that's durable, auditable, and yours.
- [Expand Your World: Multilingual AI Training Across 242 Languages | Adaption](https://adaptionlabs.ai/blog/expand-your-world): Expand Your World is a feature of Adaptive Data that scales any dataset across 242 languages and localizations. Start from 10 examples and get up to 2,420 diverse, high-quality outputs.
- [AutoScientist: Automating the Science of Model Training | Adaption](https://adaptionlabs.ai/blog/autoscientist): AutoScientist automates the full model training loop, co-optimizing data and recipes until your model converges. Outperforms human-configured training by 35% on average.
- [Adaptive Data: Designed for Change | Adaption](https://adaptionlabs.ai/blog/adaption-launches-adaptive-data-beta): Adaptive Data shapes and optimizes text, document, and image datasets for model training across 242 languages. Built for builders who need AI that evolves.
- [Adaption Research Grant Program: Free Platform Access for Academic AI Research](https://adaptionlabs.ai/blog/adaption-research-grant-program): The Adaption Research Grant Program supports academic researchers worldwide with platform access, community, and resources to explore adaptive data systems and AI.
- [Adaption Grants: Free Platform Access for Academic AI Research](https://adaptionlabs.ai/grants): Adaption's Research Grant Program gives academic researchers free access to our adaptive AI platform. Global program, rolling applications. Apply now.
- [Adaption for Startups: Adaptive AI for Early-Stage Teams](https://adaptionlabs.ai/blog/adaption-for-startups): Adaption for Startups gives early-stage teams access to the Adaptive Data Plus plan and free credits to build AI that continuously learns and adapts from day one.
- [Research grant program — Apply | Adaption](https://adaptionlabs.ai/research-grant-program-apply): Submit your proposal for the Adaption research grant program.
- [Adaption for Startups — Apply for the grant](https://adaptionlabs.ai/adaption-for-startups/apply): Apply to the Adaption for Startups grant program — credits, support, and partnership for early-stage teams building adaptive AI.
- [Adaption for Startups | AI for Early Stage Business | Adaption](https://adaptionlabs.ai/adaption-for-startups): Adaption for Startups gives early-stage AI teams platform credits, 242-language support, and 82% quality gains on data. Apply for the program today.
- [Ambassador program — Application | Adaption](https://adaptionlabs.ai/ambassadors-application): Apply to join the Adaption ambassador program.
- [Adaption Ambassadors — Code of Conduct | Adaption](https://adaptionlabs.ai/ambassadors-code-of-conduct): Code of conduct for participants in the Adaption Ambassadors program.
```
