from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, ForeignKey, Text
from sqlalchemy.orm import sessionmaker, relationship, declarative_base
import os

# Create database engine
DATABASE_URL = "sqlite:///./qa.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

# Create declarative base
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    role = Column(String, nullable=False)  # 'teacher' or 'student'
    student_id = Column(String)
    
    # Relationships
    answers = relationship("Answer", back_populates="user")

class Class(Base):
    __tablename__ = "classes"
    
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    teacher_id = Column(String, ForeignKey("users.id"), nullable=False)
    join_code = Column(String, nullable=False)

class Enrollment(Base):
    __tablename__ = "enrollments"
    
    id = Column(Integer, primary_key=True)
    class_id = Column(String, ForeignKey("classes.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)

class Question(Base):
    __tablename__ = "questions"
    
    id = Column(String, primary_key=True)
    class_id = Column(String, ForeignKey("classes.id"), nullable=False)
    teacher_id = Column(String, ForeignKey("users.id"), nullable=False)
    type = Column(String, nullable=False)  # 'mcq' or 'short'
    text = Column(Text, nullable=False)
    choices = Column(Text)  # JSON string for MCQ choices
    is_active = Column(Boolean, default=True)
    created_at = Column(Float, nullable=False)  # Unix timestamp
    audio_path = Column(String)  # Path to original audio file (if voice question)
    
    # Relationships
    answers = relationship("Answer", back_populates="question")

class Answer(Base):
    __tablename__ = "answers"
    
    id = Column(Integer, primary_key=True)
    question_id = Column(String, ForeignKey("questions.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    payload = Column(Text, nullable=False)  # Answer text or MCQ choice
    answered_at = Column(Float, nullable=False)  # Unix timestamp
    audio_path = Column(String)  # Path to original audio file (if voice answer)
    
    # Relationships
    question = relationship("Question", back_populates="answers")
    user = relationship("User", back_populates="answers")

class StudentQuestion(Base):
    __tablename__ = "student_questions"
    
    id = Column(Integer, primary_key=True)
    class_id = Column(String, ForeignKey("classes.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    text = Column(Text, nullable=False)
    status = Column(String, default="pending")  # 'pending', 'answered', 'dismissed'
    created_at = Column(Float, nullable=False)  # Unix timestamp
    audio_path = Column(String)  # Path to original audio file (if voice question)

# Create all tables
Base.metadata.create_all(bind=engine)

# Create SessionLocal class
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Dependency to get DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()