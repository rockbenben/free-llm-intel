---
vendor: anyscale
title: How Spotify Built a Robust Ray Platform with a Frictionless Developer Experience
original_title: How Spotify Built a Robust Ray Platform with a Frictionless Developer Experience
url: https://anyscale.com/blog/how-spotify-built-a-robust-ray-platform-with-a-frictionless-developer
date: 2023-11-09
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: 8e4d06a184a7
---

# How Spotify Built a Robust Ray Platform with a Frictionless Developer Experience

By [Anyscale Ray Team](https://www.anyscale.com/blog?author=anyscale-ray-team) | November 9, 2023

Update June 2024: Anyscale Endpoints (Anyscale's LLM API Offering) and Private Endpoints (self-hosted LLMs) are now available as part of the Anyscale Platform. Click [here](https://console.anyscale.com/?utm_source=anyscale&utm_medium=blog&utm_campaign=blog_callout&utm_content=june2024_product_update_subheading) to get started on the Anyscale platform.

*This blog post is part of the Ray Summit 2023 highlights series where we provide a summary of the most exciting talk from our recent LLM developer conference.*

*Disclaimer: Summary was AI generated with human edits from video transcript.*

[How Spotify Built a Robust Ray Platform with a Frictionless Developer Experience](https://www.youtube.com/watch?v=wi2Ae4mB0SY&list=PLzTswPQNepXm75Gw3wgrQTtpSYQAwQHpM&index=66)

## Key Takeaway

Spotify's journey to building a robust Ray platform with a frictionless developer experience is an inspiring story of innovation and streamlining the machine learning development process. This blog post delves into the details of their approach, covering the challenges they faced, the solutions they implemented, and the key takeaways from their experience. Learn how Spotify leveraged Kubernetes, Ray, and custom SDKs to create a user-friendly Cloud Development Environment (CDE) that simplified the development workflow for ML engineers, researchers, and data scientists.

- Spotify uses Ray to power machine learning applications like recommending personalized content, search ranking, content discovery, etc.
- Spotify built an internal ML platform called Hendrix on top of Ray, deployed on Google Kubernetes Engine. It provides tools and environments for engineers to quickly productionize ML apps.
- Spotify’s new platform, Hendrix, has an SDK with Ray and PyTorch libraries to standardize common ML tasks. It also leverages open source libraries like Hydra, DeepSpeed, etc.
- Spotify created a cloud development environment (CDE) solution to standardize dev environments and avoid issues with local setups. It provides remote cloud environments with GPUs, auto-configured with tools.
- The CDE improved productivity by eliminating environment issues, provided more compute power, and enabled frictionless onboarding for users of diverse backgrounds.
- Key lessons learned: Ensure availability, performance, and security. Allow for customization and extensibility. Use Kubernetes and leverage its features.
- Spotify integrated PyTorch support with Ray for scalable training, hyperparameter tuning, etc. The Ray ecosystem at Spotify continues to drive more ML innovations.

## How Spotify Built a Robust Ray Platform with a Frictionless Developer Experience

Spotify, a global leader in the audio streaming industry, has long been associated with cutting-edge technology. With over 515 million users and 210 million subscribers across 184 markets, the company relies on advanced machine learning (ML) applications to enhance user experiences and drive innovation. To achieve this, they embarked on a journey to build a robust Ray platform, seamlessly integrated with a frictionless developer experience.

In this blog post, we will dive deep into how Spotify accomplished this feat, breaking down the key elements of their strategy and the insights gained along the way. By the end, you'll have a comprehensive understanding of how Spotify transformed their ML development process, inspiring you to implement similar solutions in your projects.

## Background

Spotify's machine learning platform plays a pivotal role in the company's operations. It powers various applications, including personalized content recommendations, search result optimizations, and content discovery. To support these ML initiatives, Spotify's ML platform team developed a centralized machine learning platform named Hendrix.

One of the critical components of Hendrix is Ray, a powerful distributed computing framework. To leverage Ray effectively, Spotify needed to create a user-friendly Cloud Development Environment (CDE). The challenge was to provide a unified and straightforward interface that accommodated users with varying backgrounds, from ML engineers to data scientists.

## The Vision

Spotify's aim was clear: they wanted to simplify the machine learning development process. To achieve this, they envisioned a CDE that would streamline the workflow for different users. The CDE would offer a flexible and efficient way to access managed Ray infrastructure, no matter the user's role or background.

In essence, the vision was to create a frictionless developer experience that enabled users to focus on their ML tasks without being bogged down by setup and configuration complexities.

## The Technical Solution

Spotify's technical solution for building this frictionless developer experience was a well-thought-out combination of technologies and custom developments. Here are the key components of their approach:

### Ray Clusters on Kubernetes

Spotify's machine learning platform is based on Kubernetes, with GPU nodes attached to it through Google Kubernetes Engine (GKE). They used the open-source Kubernetes operator called Kubeflow for orchestration. By deploying Ray clusters on Kubernetes, they provided a scalable and maintainable infrastructure.

### Python SDK with Ray and PyTorch

To provide a seamless experience for their users, Spotify built a custom Python SDK that included Ray and PyTorch libraries. This SDK simplifies the process of accessing Ray infrastructure and accelerates ML application development. It caters to users with various backgrounds and requirements.

### Cloud Development Environments

Spotify created Cloud Development Environments (CDEs) to enable users to work in the cloud seamlessly. These CDEs are based on Kubernetes, offering a quick startup, low latency, and the ability to work from any device. Users can instantly set up fully configured development environments, eliminating the need to troubleshoot broken configurations on their local machines.

### Custom vs. Code Extensions

Spotify recognized that users had diverse preferences when it came to their development environment. To cater to this, they developed custom vs. Code extensions. These extensions integrate with other parts of Spotify's ecosystem, allowing users to query internal data endpoints, run custom SQL engines, and more.

### Ecosystem Support

Spotify also leveraged Ray's broader ecosystem, integrating popular ML libraries like Hugging Face, DeepSpeed, PyG, and others. This approach ensured that users could access a wide range of tools and solutions to tackle various ML problems.

## Lessons Learned

Spotify's journey to building a frictionless developer experience highlighted several key lessons and insights:

### Availability and Performance

Ensuring high availability and fast startup times is crucial for any developer environment. Spotify emphasized the need for a fast, highly available reverse proxy to optimize the user experience.

### Customization and Extensibility

Offering a high level of customization for both personal and repository-level configuration is essential. Users should be able to personalize their environment according to their preferences.

### Security and Telemetry

Designing with security in mind is vital. Implement features like access control, authorization, and telemetry to provide a secure and observable platform.

### Efficiency and Cost Savings

Streamline the platform to maximize efficiency and reduce costs. Implement features like idle shutdown to save resources and minimize expenses.

### Integration with Existing Tools

Consider how the new platform will integrate with existing tools and workflows within your organization. A seamless integration can significantly improve the user experience.

## The Future

Spotify's journey to building a frictionless developer experience doesn't end here. They have ambitious plans for the future, including completing PyTorch development on Ray, optimizing ML compute accelerator allocation, and further platformizing their development environment to offer better accessibility, reliability, and observability.

## Conclusion

Spotify's successful transformation of its ML development process is a testament to the power of innovation and thoughtful planning. By combining technologies like Ray, Kubernetes, and custom SDKs, they have created a user-friendly Cloud Development Environment that caters to the needs of ML engineers, researchers, and data scientists.

The key takeaways from their journey are applicable to anyone looking to streamline their development workflow:

**Simplify the Development Process**: Strive to eliminate complexities in the development process and empower users to focus on their tasks.

**Leverage the Right Technologies**: Choose the right technologies and tools that align with your vision and needs.

**Customization and Extensibility**: Provide options for users to customize their environment to suit their preferences.

**Security and Telemetry**: Prioritize security and monitoring for a secure and observable environment.

**Integration and Scalability**: Ensure that the platform integrates seamlessly with existing tools and can scale as your organization grows.

Spotify's journey showcases the potential for organizations to streamline their machine learning development, and the insights gained along the way are valuable for anyone embarking on a similar transformation.

By taking inspiration from Spotify's story, you can make your own developer experience more frictionless, efficient, and user-friendly, ultimately driving innovation in your projects and products.

Sign up now for[ Anyscale endpoints](https://www.anyscale.com/endpoints?utm_source=anyscale&utm_campaign=ray-highlights-2023-blog) and get started fast or[ contact sales](https://www.anyscale.com/signup?utm_source=anyscale&utm_campaign=ray-highlights-2023-blog) if you are looking for a comprehensive overview of the Anyscale platform.
