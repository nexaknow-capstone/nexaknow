<!--
Faithful Markdown conversion of "docs/product/capstone-final-report.pdf".
Wording, spelling and punctuation follow the PDF. Figures are not embedded; each one is marked
with a labelled placeholder and the PDF page it appears on. Where a diagram's text could be read
reliably, its content is transcribed below the placeholder.
-->

> **[Figure placeholder — Sydney Metropolitan Institute of Technology logo and letterhead. Not converted; see PDF page 1.]**

# Secure Enterprise AI Copilot

**A Web Based**

By

Prashanna Sharma - SM20240763

Md Mainul Islam Fahim - SM20241488

Martin Merino - SM20233417

M M Tariqul Islam – SM20240002

Major:

Information Systems (IS) and Cyber Security (CS)

Institution:

Sydney Metropolitan Institute of Technology

Trimester 2, 2026

Submission date:

10/8/2026

## Abstract

Many businesses and other types of organizations produce a lot of internal information in the form of rules or guidelines (policies, reports, and so on, and a lot of more specialized documents). Because of this, it takes employees a considerable amount of time to look through several different computer systems to find the information they are looking for. But if they use general kinds of computer programs that use artificial intelligence (AI), there are two main concerns: that the information might not be kept private and secure and that it may end up being incorrect. A new idea is to develop a tool called a Secure Enterprise AI Copilot. It will be a program that people can access from a web browser, and it is intended to make it easier for people inside an organization to get the information that they need, while still protecting that information from unauthorized access. As part of this idea, researchers are looking at various real-world examples of how this kind of thing has been done before, and at the different technologies that are available. They are then going to use what they have learned from this research to design the plan for the system and a model of what the system's user interface should look like.

## Acknowledgement of Country

We acknowledge the Gadigal people of the Eora Nation as the Traditional Custodians of the land on which this project was undertaken, where the Sydney Metropolitan Institute of Technology now stands. We pay our respects to their Elders past and present, and recognize their continuing connection to the land, waters, and community.

We also recognize that traditional Aboriginal knowledge is held within the Aboriginal Custodianship of Country, the oldest continuing knowledge system in the world, and in this we show respect to all Aboriginal and Torres Strait Islander peoples.

## Statement of Originality

I declare that this thesis represents my own original work and has not been submitted previously, either in whole or in part, for the award of any degree, diploma, or other qualification at any institution. To the best of my knowledge, the thesis contains no material previously published or written by another person, except where due acknowledgement has been made through appropriate citation and referencing.

Prashanna Sharma - SM20240763

Md Mainul Islam Fahim - SM20241488

Martin Merino - SM20233417

M M Tariqul Islam – SM20240002

Date:

10/8/2026

## Table of Contents

Page numbers are those printed in the PDF's table of contents.

- Chapter 1 – Introduction ... 6
  - 1.1 Background ... 6
  - 1.2 Project Objectives ... 6
  - 1.3 Scope of the Project ... 7
  - 1.4 Problem Statement ... 7
  - 1.5 Structure of the Report ... 8
- Chapter 2 – Literature Review ... 8
  - 2.1 Overview of Existing Research / Technologies ... 9
  - 2.2 Gaps in the Literature ... 9
  - 2.3 Theoretical Framework / Concepts ... 9
- Chapter 3 – Requirements and Design ... 10
  - 3.1 Software Requirements Specification (SRS) ... 10
    - Functional Requirements ... 10
    - Non-functional requirements ... 11
    - User Stories ... 12
      - US1 – User Authentication ... 12
      - US2 – Ask the AI Assistant ... 12
      - US3 – View Source Documents ... 12
      - US4 – Upload Enterprise Documents ... 12
      - US5 – Manage Enterprise Documents ... 12
      - US6 – Manage Users and Roles ... 12
      - US7 – Monitor System Activity ... 13
    - Use Case ... 13
  - 3.2 Design Documentation ... 14
  - 3.3 Technology Stack ... 17
    - Back-end Technologies ... 18
    - Front-End Technologies ... 18
    - Database Technologies ... 18
    - Artificial Intelligence Technologies ... 18
    - DevOps and Deployment ... 18
    - Security Technologies ... 18
    - Authentication Technologies ... 18
  - 3.4 Ethics, Privacy, and Security Considerations ... 18
- Chapter 4 – Result and Analysis ... 19
  - 4.1 Data Analysis / Testing Results ... 24
  - 4.2 System Performance ... 24
  - 4.3 Case Studies / Use cases ... 25
    - Case Study 1 ... 25
    - Case Study 2 ... 25
    - Case Study 3 ... 25
  - 4.4 Evaluation ... 25
    - Strengths ... 25
    - Limitations ... 25
    - Future Improvements ... 25
- Chapter 5 – Conclusions ... 25
  - 5.1 Summary of Findings ... 26
  - 5.2 Project Impact ... 26
- References ... 26

## Chapter 1 – Introduction

The first chapter introduces the business problem, shows why it is important, describes the objectives of the software, and outlines the structure of the report. It provides the overall context of the proposed Secure Enterprise AI Copilot and establishes the foundation for the technical and research chapters that follow.

### 1.1 Background

In today's world, many companies generate a vast amount of digital information like procedures, policies, reports, technical documentation, and other business records. As the organization keeps growing, trying to manage and retrieve this information can become harder. Employees spend most of their time searching through multiple systems or documents trying to find the information they need, which can reduce productivity and delay decision-making.

Most of the time, the systems that are in place today to find and use these documents rely heavily on keyword-based searches, meaning users must know the exact words or phrases. This process usually returns incomplete or irrelevant information due to the lack of context the request is having. Artificial intelligence, Large Language Models, and Retrieval-Augmented Generation (RAG) have shown the world that there are better ways to go through this process and get better results.

To overcome these challenges, this project proposes the development of a Secure Enterprise AI Copilot, a web application based on AI that is designed to help companies access their internal knowledge more efficiently while having strong security. This software combines AI-powered search with enterprise authentication, Role-Based Access Control (RBAC), and Retrieval-Augmented Generation to ensure that the answer that is generated comes only from approved documents.

### 1.2 Project Objectives

The Secure Enterprise AI Copilot's mission is to securely and safely extract, comprehend, and apply knowledge stored in enterprise documents and systems. As organizations accumulate greater volumes of digital information, employees increasingly struggle to locate relevant knowledge, which ultimately compromises their productivity and decision-making (Roetzel, 2019). Traditional keyword-based search engines provide huge unranked results and are unable to understand the context required to make a smart decision. To address this limitation, Retrieval-Augmented Generation (RAG) grounds language-model responses in an external, approved knowledge base, improving accuracy, and reducing the generation of fabricated answers (Gao et al., 2023). Meanwhile, confidential organizational data must not be exposed to public AI tools, so access must be tightly governed through role-based access control that enforces the principle of least privilege. The following objectives identify the specific, measurable goals toward which the project aims to contribute to the context of this business problem:

- Build an enterprise knowledge assistant application, accessible via web browser, that enables employees to input queries in natural language and receive the answers they need with context.
- Use a vector database to power Retrieval-Augmented Generation (RAG) so that responses are derived from verified content within the organization's approved documents rather than generic or fabricated information.
- Implement enterprise-class security through user authentication and Role-Based Access Control (RBAC), so that users can only access information relevant to their role.
- Ensure an audit logging system is in place that tracks user queries and system access to support accountability, traceability, and compliance assessments.
- Ensure responsible and transparent use of AI to prevent unauthorized disclosure of sensitive information and to safeguard personal and organizational data in line with privacy requirements.
- Provide a scalable, maintainable platform, deployed on a containerized, cloud-based hosting environment, that is extendable as the needs of the organization increase.

These goals work together to create a project that directly tackles the identified business problem by enhancing the speed and accuracy of information access through RAG (Gao et al., 2023), while assuring the confidentiality, integrity, and managed access of organizational information.

### 1.3 Scope of the Project

The Secure Enterprise AI Copilot target is to be a secure web based intelligent assistant that can improve enterprise knowledge management system to give information with fast and reliable access to employees. This system combines Artificial Intelligence, Retrieval Augmented Generation, and Large Language Model. This can help to retrieve information from authorized organizational documents by queries. This System has some key functionalities. It includes secure user authentication, role-based access control, enterprise document management, AI powered search, analysis, audit logging, and source supported responses. The project not only focuses on improving information but also protecting sensitive organizational data. However, it doesn't replace platforms like ERP or CRM. It also does not provide autonomous decision making or retrieve information from unrestricted public sources. These limits ensure that this project remains achievable by creating a secure and practical knowledge management section.

### 1.4 Problem Statement

Digital information like reports, emails, policies, customer records, and operational documents are generated in large amounts by modern organizations. All this information is valuable. Employees often struggle to find this information because this information is located across multiple repositories and systems. They always use traditional key search systems. But this system is difficult to understand the context and intent of queries. For this user always receive unwanted and incomplete result or irrelevant search. This system reduces productivity and delays system decisions.

The rapid adoption of AI has shown new ways to improve their information systems. However, many organizations cannot rely on general purposes of AI assistant when accessing internal documents and policies because they require greater control over authentication, user permission, audit logging, and data governance. This leads to the need to have an enterprise AI solution that combines accurate information retrieval with strong security and access control. This software addresses these challenges by proposing a Secure Enterprise AI Copilot.

### 1.5 Structure of the Report

Chapter 1- Introduction of the project, Background, abstract, scope, problem statement, report structure.

Chapter 2- Existing Literature identifies research gaps and theoretical frameworks.

Chapter 3- Proposed methodology, system architecture, implementation approach.

Chapter 4- System development, testing and evaluation.

Chapter 5- Project outcomes, limitations, and recommendations for future work.

Literature Review

## Chapter 2 – Literature Review

### 2.1 Overview of Existing Research / Technologies

Administrating organization documents and policies is a critical function in every business that relies on digital information to support daily operations. Effective knowledge management enables companies to capture, organize, and share information efficiently and improve collaboration (Dalkir, 2017).

Many traditional enterprise information systems rely on keyword-based search techniques. Although some systems effectively perform well when users know that exact sear terms, they often struggle to understand the content or intent behind natural language queries. When this happens, employees may spend too much time searching for multiple documents before getting the ones that they actually need (Manning et al., 2008).

Recent improvement in AI and LLM's have shown un upgrade in terms of how users interact with information systems. These technologies allow the user to use natural language, making this process more intuitive and efficient (Bommasani et al., 2021).

Alongside the improvements that AI has had, enterprise security remains a fundamental requirement. Authentication, Role-Base Access, and audit logging help ensure that only authorized users can access sensitive data organization information while supporting accountability and compliance with organizational security policies (Stallings, 2021).

### 2.2 Gaps in the Literature

AI powered search technologies have improved enterprise information a lot by retrieval. But there are still several limitations. Many existing systems only focus on improving search accuracy, but they are not addressing enterprise security and privacy requirements. Public AI assistants often lack transparency regarding the sources to generate responses. Few enterprise solutions combine features like RAG, RBAC, authentication, and audit logging within a single management platform.

### 2.3 Theoretical Framework / Concepts

The proposed solution is based on three key concepts: Knowledge Management Theory, Retrieval-Augmented Generation (RAG), and the Confidentiality, Integrity, and Availability (CIA) security model. Knowledge Management Theory is how companies create, organize, and share knowledge to improve decision making (Dalkir, 2017). Retrieval-Augmented Generation (RAG) improves AI by retrieving relevant documents before generating the response, so all answers are based on real organizational information (Lewis et al., 2020). The CIA model gives the security foundation of the system by protecting organizational information through all security measure like authentication, Role-Based Access Control (RBAC) and audit logging, supporting confidentiality, integrity, and availability or enterprise data (Stallings, 2021).

## Chapter 3 – Requirements and Design

### 3.1 Software Requirements Specification (SRS)

This section shows what requirements the software should have to be able to fully function as intended. It is structured in two parts: Functional Requirements and Non-Functional Requirements. Functional requirements are all the things that the software should be able to do from a user perspective and what functionality should have. Non-Functional Requirements on the other hand dictate how it should perform; these define systemic constraints (Sommerville, 2016).

#### Functional Requirements

##### FR1. User Authentication

Users should be allowed to securely authenticate before accessing the application and the content within.

##### FR2. Role-Based Access Control (RBAC)

Depending on who is logged in the system, this will only show what is available and allowed for that certain user (user or admin).

##### FR3. Document Management

Administrators will be able to upload, organize, update, and manage enterprise documents within the platform.

##### FR4. AI-Powered Search and Question Answering

The system will provide the ability to use natural language to communicate with the application and receive context-aware responses generated through Retrieval-Augmented Generation (RAG).

##### FR5. Enterprise Knowledge Retrieval

The application will retrieve important information that is going to be previously approved by administrators using vector-based semantic search.

##### FR6. Business Information Analysis

The system will provide the ability to analyze information and provide insights to support operational activities and decision-making.

##### FR7. Report Generation

These reports will be generated using enterprise information.

##### FR8. Workflow Management

The system shall provide recommendations and support for common business workflows and tasks.

##### FR9. Audit Logs

The system will record user activities, document access events, and system interactions for monitoring, auditing, and compliance purposes.

##### FR10. Secure Data Management

The system must ensure that the responses are generated only from approved company information, with sensitive data being protected from unauthorized access.

##### FR11. Source Transparency

The system must provide references to the source documents used to generate the response. By doing this, users can verify the accuracy and origin of the output.

#### Non-functional requirements

##### NFR1. Security

Enterprise information will be protected by authentication, authorization, and secure access control mechanisms implemented into the system.

##### NFR2. Performance

Responses to user queries from the system need to occur at a reasonable time under typical operational scenarios.

##### NFR3. Scalability

The system will allow for an increasing number of users, documents, and requests as needed without impacting system performance significantly.

##### NFR4. Availability

System availability is paramount; there can be no major interruptions or unavailability periods to ensure business continuity of enterprise data/knowledge.

##### NFR5. Reliability

The system will consistently deliver reliable service to users while it is in use.

##### NFR6. Usability

Users must have an efficient way to use the platform via an intuitive interface provided by the system.

##### NFR7. Maintainability

The system's modular design supports future maintenance and system upgrades.

##### NFR8. Auditability

User activity, and other system event logging will enable audit, regulatory, and investigation needs.

#### User Stories

##### US1 – User Authentication

As an employee, I want to securely log into the system so that I can access company information based on my assigned role.

##### US2 – Ask the AI Assistant

As an employee, I want to ask questions using natural language so that I can quickly retrieve information from company documents without manually searching through multiple files.

##### US3 – View Source Documents

As an employee, I want to see which documents were used to generate the AI response so that I can verify the accuracy and reliability of the information.

##### US4 – Upload Enterprise Documents

As an administrator, I want to upload new company documents, so they become available to the AI knowledge base.

##### US5 – Manage Enterprise Documents

As an administrator, I want to update or remove documents so that outdated or incorrect information is no longer used by the AI assistant.

##### US6 – Manage Users and Roles

As an administrator, I want to assign user roles and permissions so that employees can only access information appropriate to their responsibilities.

##### US7 – Monitor System Activity

As an administrator, I want to review audit logs so I can monitor user activity and support organizational security and compliance.

#### Use Case

> **[Figure placeholder — Use Case Diagram, "Secure Enterprise AI Copilot Platform". Image not embedded; see PDF page 14. The diagram's content is transcribed below.]**

Actors:

- Employee
- Administrator (generalization arrow from Administrator to Employee)
- Clerk Authentication Service

Use cases inside the "Secure Enterprise AI Copilot Platform" boundary:

| Use case | ID |
|---|---|
| Login | UC01 |
| Ask AI Question | UC02 |
| View Source Documents | UC03 |
| Upload Documents | UC04 |
| Manage Documents | UC05 |
| Manage Users | UC06 |
| Manage Roles | UC07 |
| View Audit Logs | UC08 |
| Logout | UC09 |
| Generate AI Response (OpenAI) | — |
| Retrieve Source Documents | — |
| Chunk Text | — |
| Generate Vector Embeddings | — |
| Save to pgvector | — |
| Verify Authorization (RBAC) | — |

Associations:

- Employee — Login (UC01), Logout (UC09), Ask AI Question (UC02), View Source Documents (UC03)
- Administrator — Upload Documents (UC04), Manage Documents (UC05), Manage Users (UC06), Manage Roles (UC07), View Audit Logs (UC08)
- Clerk Authentication Service — Login (UC01), Verify Authorization (RBAC)

«include» and «extend» relationships:

- Ask AI Question (UC02) «include» Generate AI Response (OpenAI)
- Ask AI Question (UC02) «include» Retrieve Source Documents
- View Source Documents (UC03) «include» Retrieve Source Documents
- View Source Documents (UC03) «extend» Ask AI Question (UC02), labelled "(after Answer)"
- Upload Documents (UC04) «include» Chunk Text
- Upload Documents (UC04) «include» Generate Vector Embeddings
- Upload Documents (UC04) «include» Save to pgvector
- UC02, UC03, UC04, UC05, UC06, UC07 and UC08 «include» Verify Authorization (RBAC)

Legend: association, «include», generalization, «extend».

This Use Case Diagram shows the primary interactions between the employees, administrator, and the Secure AI Copilot. It identifies the main functionalities, including authentication, AI-assisted document retrieval, document management, user administration, and audit logging, providing an overview of how users interact with the system.

#### System Requirements

The Secure Enterprise AI Copilot solution will always require a stable internet connection to allow users to access the platform through a browser. The system will be deployed in Amazon Web Services (AWS) EC2 instance, providing a scalable cloud environment. This will allow Employees and admins to connect with the system in a safe way. Organizational data and documents will be stored in the PostgreSQL database which supports RAG workflow.

To make it secure, the system requires authenticated user access, Role-Based Access Control (RBAC), HTTPS communication and continue connection with all services (database, AI).

By having all of this in place, the system can provide the necessary infrastructure to deliver secure access to documents and policies while delivering good system performance and data protection.

### 3.2 Design Documentation

This chapter goes through the design documentation for the proposed solution. It describes the architecture, navigation structures, object-oriented design, and database model used to be able to implement this solution. The diagrams in this section show a visual representation of how the system parts interact with each other, and this software is organized.

#### System Architecture

The Secure Enterprise AI Copilot has a multi-layered architecture that is designed to give secure, scalable and efficient access to organization documents and knowledge. It separates the presentation layer, application layer, authentication services, database, and AI components to improve maintainability and system security.

The software uses Retrieval-Augmented Generation (RAG) architecture, where enterprise documents are stored and indexed in PostgreSQL with support of pgvector. When a user for example, submits a question, the system gets the information that tis more relevant depending on the content of the document, verifiers user permissions through the Role-Based Access Control (RBAC), and response with the context to the AI model to generate the response.

To be able to ensure security through the process, the architecture includes Clerk Authentication for user authentication, RBAC for access control, and audit login to record user activities. All of this helps to protect companies' information and ensure that only authorized users can access certain pieces of information.

#### Site Map

> **[Figure placeholder — Site Map diagram. Image not embedded; see PDF page 16. The diagram's content is transcribed below.]**

- Login
  - Dashboard
    - Chat Interface
      - View Source Documents
    - Documents
      - Upload Documents
      - Manage Documents
    - Admin Panel
      - Manage Users
      - Manage Roles
      - View Audit Logs
    - Logout

#### Class Diagrams

> **[Figure placeholder — "Secure Enterprise AI Copilot — UML Class Diagram (Design Phase)". Image not embedded; see PDF page 17. The diagram's content is transcribed below.]**

Classes (`-` attribute, `+` operation, as shown in the diagram):

| Class | Attributes | Operations |
|---|---|---|
| User | - userId<br>- name<br>- email<br>- passwordHash<br>- role | + login()<br>+ logout() |
| Administrator | — | + uploadDocument()<br>+ manageDocument()<br>+ manageUsers()<br>+ manageRoles()<br>+ viewAuditLogs() |
| ChatSession | - sessionId<br>- createdAt | + startSession()<br>+ endSession() |
| Message | - messageId<br>- question<br>- response<br>- timestamp | + askQuestion() |
| Document | - documentId<br>- title<br>- category<br>- filePath<br>- uploadDate<br>- status | + upload()<br>+ delete() |
| AuditLog | - logId<br>- action<br>- timestamp | + recordAction() |
| AIService | — | + generateResponse()<br>+ retrieveDocuments() |
| VectorStore | — | + storeEmbeddings()<br>+ retrieveRelevantChunks() |

Relationships:

| From | Relationship | To | Multiplicity |
|---|---|---|---|
| Administrator | Inheritance (generalization) | User | — |
| User | create | ChatSession | 1 to 0..* |
| ChatSession | contains | Message | 1 to 1..* |
| Administrator | uploads / manages | Document | 1 to 0..* |
| User | generates | AuditLog | 1 to 0..* |
| Administrator | generates | AuditLog | 1 to 0..* |
| AIService | generates response for (dashed) | Message | — |
| AIService | retrieves from (dashed) | VectorStore | — |
| VectorStore | indexes | Document | 1 to 0..* |

This Class Diagram shows the main classes of the system and their relationships. It presents how users, administrators, documents, chat sessions, messages, audit logs, and AI services interact inside the system.

#### ERD (Entity- Relationship Diagram)

> **[Figure placeholder — "Secure Enterprise AI Copilot — Entity Relationship Diagram" (subtitle: "PostgreSQL + pgvector | Crow's Foot Notation with Optionality | 3NF"). Image not embedded; see PDF page 18. The diagram's content is transcribed below.]**

Entities:

##### Roles

| Key | Column | Type |
|---|---|---|
| PK | role_id | INT |
| | role_name | VARCHAR(50) |
| | description | VARCHAR(255) |

##### Role_Permissions (green table)

| Key | Column | Type |
|---|---|---|
| PK, FK | role_id | INT |
| PK, FK | category_id | INT |
| | can_query | BOOLEAN |
| | can_upload | BOOLEAN |

##### Document_Categories (green table)

| Key | Column | Type |
|---|---|---|
| PK | category_id | INT |
| | category_name | VARCHAR(50) |

##### Users

| Key | Column | Type |
|---|---|---|
| PK | user_id | INT |
| FK | role_id | INT |
| | full_name | VARCHAR(100) |
| UK | email | VARCHAR(255) |
| | password_hash | VARCHAR(255) |
| | status | VARCHAR(20) |
| | created_at | TIMESTAMP |

##### Documents

| Key | Column | Type |
|---|---|---|
| PK | document_id | INT |
| FK | category_id | INT |
| FK | uploaded_by | INT |
| | title | VARCHAR(255) |
| | file_name | VARCHAR(255) |
| | file_path | VARCHAR(500) |
| | index_status | VARCHAR(20) |
| | upload_date | TIMESTAMP |

##### Audit_Logs

| Key | Column | Type |
|---|---|---|
| PK | log_id | INT |
| FK | user_id | INT |
| | action | VARCHAR(100) |
| | resource_accessed | VARCHAR(255) |
| | ip_address | VARCHAR(45) |
| | result | VARCHAR(20) |
| | event_time | TIMESTAMP |

##### Chat_Sessions

| Key | Column | Type |
|---|---|---|
| PK | session_id | INT |
| FK | user_id | INT |
| | title | VARCHAR(100) |
| | created_at | TIMESTAMP |

##### Document_Chunks

| Key | Column | Type |
|---|---|---|
| PK | chunk_id | INT |
| FK | document_id | INT |
| | chunk_text | TEXT |
| | embedding_vector | VECTOR(1536) |
| | chunk_order | INT |

##### Messages

| Key | Column | Type |
|---|---|---|
| PK | message_id | INT |
| FK | session_id | INT |
| | sender_type | VARCHAR(10) |
| | content | TEXT |
| | created_at | TIMESTAMP |

##### Message_Sources (green table)

| Key | Column | Type |
|---|---|---|
| PK, FK | message_id | INT |
| PK, FK | chunk_id | INT |
| | relevance_score | FLOAT |

Relationships (each drawn as mandatory one to zero or many):

| One side | Relationship | Many side |
|---|---|---|
| Roles | grants | Role_Permissions |
| Document_Categories | is covered by | Role_Permissions |
| Roles | assigns | Users |
| Document_Categories | classifies | Documents |
| Users | uploads | Documents |
| Users | generates | Audit_Logs |
| Users | starts | Chat_Sessions |
| Chat_Sessions | contains | Messages |
| Documents | is split into | Document_Chunks |
| Messages | cites | Message_Sources |
| Document_Chunks | is cited in | Message_Sources |

Legend: PK = Primary Key, FK = Foreign Key, UK = Unique Key | —|| mandatory one, —o< zero or many | Green tables = RBAC / junction tables.

The Entity Relationship Diagram illustrates the structure of the proposed database. It identifies the entities, attributes, primary and foreign keys, and the relationship between the entities.

### 3.3 Technology Stack

This section goes through the technologies that will be used to develop the solution. The chosen technologies were selected based on scalability, performance, and suitability for this project.

#### Justification for chosen programming languages

##### Back-end Technologies

On the server side, Fast API and Python are the technologies that will be used. Fast API delivers high performance, automatic API documentation, and seamless integration with Python's AI ecosystem. The backend is responsible for business logic, document processing, communication with databases, and the interaction with Open AI API to generate responses.

##### Front-End Technologies

The user will be interacting with React and Typescript on the front end. React provides component-based architecture that makes the development easier and gives the chance to reuse interface elements, while TypeScript improves cod quality through static typing.

##### Database Technologies

The system uses PostgreSQL

##### Artificial Intelligence Technologies

The AI service that will feed this will be the OpenAI API with Retrieval-Augmented Generation (RAG) to provide intelligent responses based on organizational knowledge. The system retrieves relevant information and does this improve accuracy, reduces AI hallucinations, and provides source-supported answers.

##### DevOps and Deployment

Docker was the selected container for the software to be in. It provides a consistent environment so it can properly work in production and deployment across different settings. GitHub Actions will be used for testing and deployment to be able to work with continuous integrations dn continues deployment (CD/CD). AWS EC2 on the other hand will be the cloud environment where the application will be deployed.

##### Security Technologies

Role-Based Access Control (RBAC) is the protocol and system that will allow users to access information a function in a secure way and appropriate for their role in the company. The system also has audit logging to record important activity. HTTPS/TLS is planned to protect information while it is transmitted between user and server.

##### Authentication Technologies

Clerk is the secure user authentication that the system will use. It verifies the identity of users and administrators. While the system will manage Role-Based Access Control, Clerk is the one that is going to oversee validating the user or admin in entering the environment.

### 3.4 Ethics, Privacy, and Security Considerations

If the system uses AI, it requires careful consideration of accuracy, privacy, and security. The proposed system uses Retrieval-Augmented Generation (RAG) so the answer that the AI will give is based on the company's information. Source documents are also provided with responses, so users can verify the information and reduce the risk of relying on incorrect AI=generated answers. So, to address these issues Clerk will verify user while Role-Based Access Control (RBAC) ensure that only allowed users can see certain pieces of information.

## Chapter 4 – Result and Analysis

### Login Screen

Here the user enters the email and password to log in from the browser. The role of the user (Manager, Finance Officer, Tester, etc.) is already assigned to the account by the admin, so the user cannot choose their own access level. This is the first step of the RBAC system, and failed login attempts are also recorded in the audit log. This design has made it simple to look secure at first glance. Having this page is because without this access, the company will not give permission for sure. This is because the other pages fully depend on this page, hence this is present for the workflow first.

> **[Figure placeholder — Login Screen prototype screenshot. Not converted; see PDF page 21.]**

### Dashboard

On the page after login, it shows the total query number, indexed document number, active users, and response time. It also has recent activity and quick action buttons, so that the user can move to an important page very quickly. This one only provides an overall overview so that the user can see everything at a glance without going to the feature. This is mainly used for saving time, and all the screens are attached with it.

> **[Figure placeholder — Dashboard prototype screenshot. Not converted; see PDF page 22.]**

### Chat Interface

This page is a very important part of the application. Here the user asks any question in their own simple language to get information from the company's existing documents. It provides the answer to the question along with the sources it is coming from, to maintain the transparency of the documents. From here, the user certainly gets the real value of AI-Copilot. Showing the source of the question increases the usability, and the user does not specifically require searching for the documents. The sources are indicated on the document by numbered chips with the name of the document and the page number, for instance [1] Q3-Finance-Report.pdf p.12, so that the user can check the origin of the answer. The citations also display the specific page number or the specific sheet from a particular source, and answers can be made from several different file formats including PDF, Word, and Excel. In addition, when the user requests to know about documents that they don't have access to, the AI will not respond, present an 'Access denied' message, and also will log the attempt and notify the user that the attempt was blocked.

> **[Figure placeholder — Chat Interface prototype screenshots (two screenshots). Not converted; see PDF page 23.]**

### Documents / Knowledge Base

This page shows the company's knowledge base, where all uploaded documents are listed with their category, size, and status (Indexed/Processing). New documents can be added through the 'Upload a new document' quick action on the Dashboard. Below, it shows the category, size, and status (Indexed/Processing) of each document. The sidebar is the same as the other screens, so the user can move to Chat or Dashboard easily. Another important point is that the document list is filtered by role — a user with limited permission only sees the general documents, and the restricted categories like Finance and HR are hidden completely. AI can only give the answer using the data uploaded here. This is important for admins or department leads. It is directly connected with Chat — whatever is uploaded here becomes searchable there.

> **[Figure placeholder — Documents / Knowledge Base prototype screenshots (two screenshots). Not converted; see PDF page 24.]**

### Admin Panel

On this page, the root admin can change the role of the IAM users. It also shows a live audit log of when and who used the system (login, logout, queries, access denied, etc.), with every event marked as Success or Denied and updated instantly. Access to this page is itself protected by RBAC — if a user without admin permission tries to open it, they are blocked and the attempt is logged. The access control is also granular: a restricted user is denied Finance, HR, and Legal queries but still receives full answers from General documents, so the system blocks only what the role does not permit rather than blocking the user completely. This policy makes security transparent. User management and audit logs have been separated into another tab so that the admin is not overwhelmed. It works in the background to oversee it.

> **[Figure placeholder — Admin Panel prototype screenshot. Not converted; see PDF page 25.]**

### 4.1 Data Analysis / Testing Results

The evaluation focuses on the user interface prototype rather than back-end functionality. Each screen and the user workflow (Login → Dashboard → Chat → Document Upload → Admin Panel) were evaluated to see if the navigation is intuitive, the workflow is logical, and the interface supports the project objectives.

The user interface shows that user-friendly navigation structure through the use of sidebar across all screens. The workflow follows a logical sequence; this allows the user to move in a very easy way inside the application. Administrative functions are separated from the standard user feature to recued interface complexity. The protype works well and meets the objectives.

### 4.2 System Performance

At this stage,

The software has been evaluated based on the expected functionality. The protype meets the objectives established in Chapter 1 by providing a secure front end to access the organizational knowledge. The separation between employee and admin functions, role-based navigation, and document management workflow demonstrates that the design is secure.

### 4.3 Case Studies / Use cases

#### Case Study 1

The employee searches for data, logs in, asks in the chat, and the AI gives the answer with sources. This reduces the task and makes it reasonable.

#### Case Study 2

Administrator Uploading Documents. The admin logs in and drags a file into the Upload page. The status shows "Processing," and once ready, the AI can use it. The status column lets the admin know when the document becomes usable.

#### Case Study 3

Administrator Audit Log. The admin can log into their admin panel and check the log file to see who tried to get access and who was denied. This helps get rid of suspicious activity.

### 4.4 Evaluation

#### Strengths

Clean design, consistent navigation, enterprise-style look, clear workflow, source transparency.

#### Limitations

It is just a UI prototype; we have not yet connected the backend, checked with real user testing, and the AI answers are just example data.

#### Future Improvements

We will add the FastAPI backend, PostgreSQL+pgvector, GitHub Actions, OpenAI API implementation, and check the usability with real users.

## Chapter 5 – Conclusions

### 5.1 Summary of Findings

The whole process of the project analysis showed that the organization can benefit from a product like Secure Enterprise AI Copilot. All the systems parts like RBAC, RAG and Clerk can provide a secure way to have AI powered application that will handle and know the companies documents and policies and giving useful answer form that material to authorized users and admins within the system.

The UI protype showed as well that the front end of the application is working and responding to every business requirements until now.

Overall, the findings support the feasibility of the proposed system.

### 5.2 Project Impact

The proposed software could improve how employees find and use organizational information by reducing the need to manually search through multiple documents and systems. Natural language interaction can make information easier to access, while RAG and source citations can improve transparency and help users verify AI-generated responses. From a security perspective, authentication, RBAC, and audit logging can help organizations maintain control over sensitive information and monitor system activity. The project also provides a foundation for future development in Capstone 2, where the proposed architecture and prototype can be implemented as a functional system and evaluated with real users.

## References

- Bommasani, R., Hudson, D. A., Adeli, E., Altman, R., Arora, S., von Arx, S., et al. (2021). On the opportunities and risks of foundation models. Stanford Center for Research on Foundation Models.
- Dalkir, K. (2017). Knowledge management in theory and practice (3rd ed.). MIT Press.
- Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. Advances in Neural Information Processing Systems, 33, 9459–9469.
- Manning, C. D., Raghavan, P., & Schütze, H. (2008). Introduction to information retrieval. Cambridge University Press.
- Stallings, W. (2021). Effective cybersecurity: A guide to using best practices and standards (2nd ed.). Addison-Wesley.
- Roetzel, P. G. (2019). Information overload in the information age: A review of the literature from business administration, business psychology, and related disciplines with a bibliometric approach and framework development. *Business Research, 12*(2), 479–522. https://doi.org/10.1007/s40685-018-0069-z
- Sommerville, I. (2016). Software engineering (10th ed.). Pearson.
- Gao, Y., Xiong, Y., Gao, X., Jia, K., Pan, J., Bi, Y., Dai, Y., Sun, J., Wang, M., & Wang, H. (2023). Retrieval-Augmented Generation for Large Language Models: A Survey. *arXiv*. https://arxiv.org/abs/2312.10997
