from fastapi import FastAPI,HTTPException,Depends,Header,File,UploadFile,BackgroundTasks
import shutil
import os
from pydantic import BaseModel
from datetime import date
from datetime import datetime
from typing import List
import math
from sqlalchemy import create_engine,Column,Integer,String,Float,Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker,Session,DeclarativeBase
app=FastAPI(title="Gaspix API - Gestion du Gaspillage Alimentaire")
API_KEY_SECRET = "Gaspix_Secure_2026"
from fastapi.security import APIKeyHeader
api_key_scheme = APIKeyHeader(name="x-api-key")
class DonationCreate(BaseModel):
    barcode: str = None
    nom: str
    description: str
    quantity:str
    category:str
    expiration_date:str = None
    type:str
    pickup_address:str
    storage_conditions:str
    latitude: float = None
    longitude:float = None
    store_id: int
    store_name: str
class Review(BaseModel):
    donation_id: int
    stars: int
    comment: str
donations_db = []
reviews_db = []
charities = [{"name":"Restos du coeur","lat":48.8566,"lon":2.3522},{"name":"secours Populaire","lat": 48.8647,"lon": 2.3327},{"name":"Banque Alimentaire","lat": 48.8700, "lon": 2.3400}]
SQLALCHEMY_DATABASE_URL = "sqlite:///./gaspix.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL,connect_args={"check_same_thread":False})
SessionLocal = sessionmaker(autocommit=False,autoflush=False, bind=engine)
class Base(DeclarativeBase):
    pass
class DonationDB(Base):
    __tablename__ = "donation"
    id = Column(Integer,primary_key=True, index=True)
    barcode = Column(String,index=True)
    nom = Column(String)
    description = Column(String)
    quantity = Column(String)
    category= Column(String)
    status = Column(String,default="Disponible")
    expiration_date = Column(String)
    type = Column(String)
    disponibilite = Column(Boolean, default=True)
    pickup_address = Column(String)
    storage_conditions = Column(String)
    latitude = Column(Float,nullable=True)
    longitude = Column(Float,nullable=True)
    store_id = Column(Integer,nullable=True)
    store_name = Column(String,nullable=True)
    image_url = Column(String,nullable=True)
class ReviewDB(Base):
    __tablename__="reviews"
    id = Column(Integer,primary_key=True, index=True)
    donation_id = Column(Integer)
    stars = Column(Integer)
    comment = Column(String)
def get_db():
    db = SessionLocal()
    try:
        yield db 
    finally:
        db.close()
Base.metadata.create_all(bind=engine)
def calculate_distance(lat1:float,lon1:float,lat2:float,lon2:float):
    return math.sqrt((lat1 - lat2)**2 + (lon1 - lon2)**2)
@app.get("/")
async def read_root():
    return {"message":"Bienvenue sur l'API Gaspix","status" : "Running"}

def envoyer_notification(nom_objet:str, type_objet: str):
    print(f"---NOTIFICATION TEMPS REEL : un nouveau don ({type_objet})de type ({type_objet})est disponible!---")
@app.post("/donations/add")
async def add_donation(donation:DonationCreate,background_Tasks:BackgroundTasks, x_api_key:str=Depends(api_key_scheme),db:Session = Depends(get_db)):
    if x_api_key !="Gaspix2026":
        raise HTTPException(status_code=403,detail="Accès non autorisé")
    if donation.expiration_date:
        try:
            exp_date = datetime.strptime(donation.expiration_date,"%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400,detail="Format de date invalide.Utilisez AAAA-MM-JJ")
    new_donation = DonationDB(barcode=donation.barcode,nom=donation.nom,description=donation.description,quantity=donation.quantity,type=donation.type,category=donation.category,expiration_date=donation.expiration_date,disponibilite=True)
    db.add(new_donation)
    db.commit()
    db.refresh(new_donation)
    background_Tasks.add_task(envoyer_notification, donation.nom,donation.type)
    return { "status": "conforme","message": "Don enregistré avec succès","id": new_donation.id}
@app.post("/reviews/add")
async def add_review(review:Review, db: Session = Depends(get_db)):
    if review.stars < 1 or review.stars >5:
       raise HTTPException(status_code=400,detail="La note doit etre comprise entre 1 et 5" ) 
    new_review = ReviewDB(donation_id=review.donation_id,stars=review.stars,comment=review.comment)
    db.add(new_review)
    db.commit()
    db.refresh(new_review)
    return {"status":"success","message":"Merci pour votre évaluation!","review_id":new_review.id}
@app.get("/donations/search")
async def search_donations(store:str = None,db:Session = Depends(get_db)):
    query = db.query(DonationDB)
    if store:
        query=query.filter(DonationDB.store_id == store)
    results = query.all()
    return results if results else []
@app.delete("/donation/delete/{donation_id}")
async def delete_donation(donation_id: int,db: Session = Depends(get_db)):
    donation = db.query(DonationDB).filter(DonationDB.id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=404,detail="Donation non trouvée")
    db.delete(donation)
    db.commit()
    return{"status":"success","message":f"La donation avec l'ID{donation_id} a été supprimée avec succès"}
@app.get("/donation/{donation_id}/details")
async def get_donation_details(donation_id:int, db: Session = Depends(get_db)):
    donation = db.query(DonationDB).filter(DonationDB.id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=404,detail="Donation non trouvée")
    reviews = db.query(ReviewDB).filter(ReviewDB.donation_id == donation_id).all()
    return{"donation": donation,"avis": reviews,"nombre_total_avis":len(reviews)}
@app.put("/donations/{donation_id}/status")
async def update_donation_status(donation_id: int, new_status: str,db: Session = Depends(get_db)):
    donation = db.query(DonationDB).filter(DonationDB.id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=404,detail="Donation non trouvée")
    donation.status = new_status
    db.commit()
    return{"status": "success", "new_status": "Récupéré"}
@app.get("/stats")
async def get_stats(token: str,db: Session = Depends(get_db)):
    if token !="Gaspix2026":
          raise HTTPException(status_code=403,detail="Accès refusé : Sécurité de Gaspix")
    total = db.query(DonationDB).count()
    co2_saved = total * 2.5
    return{"status":"Sécurisé","total_donations": total,"co2_saved_kg": co2_saved,"impact": f"Impact social:{total} dons. Impact écologique:{co2_saved}kg co2 évités."}
@app.get("/donations/search")
async def search_donations(category: str = None, status: str = "Disponible",db: Session = Depends(get_db)):
    query = db.query(DonationDB)
    query = query.filter(DonationDB.status == status)
    if category:
        query = query.filter(DonationDB.category == category)
        results = query.all()
        return{"count": len(results),"results":results}
@app.put("/donation/claim/{donation_id}")
async def claim_donation(donation_id: int,x_api_key:str = Header(None), db: Session = Depends(get_db)):
    if x_api_key != API_KEY_SECRET:
        raise HTTPException(status_code=401,detail="Action interdite sans clé de sécurité")
    donation = db.query(DonationDB).filter(DonationDB.id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=404,detail="Donationn non trouvée")
    donation.status = "Recu" 
    db.commit
    return{"message": f"Le don {donation_id} a été marqué comme recu !"}
@app.get("/donations/available")
async def get_available_donation(db:Session = Depends(get_db)):
    donations = db.query(DonationDB).filter(DonationDB.status == "Disponible").order_by(DonationDB.expiration_date.asc()).all()
    return donations
@app.post("/donations/{donation_id}/upload")
async def upload_donation_photo(donation_id:int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    donation = db.query(DonationDB).filter(DonationDB.id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=404,detail="Donation non trouvée")
    os.makedirs("uploads",exist_ok=True)
    file_path = f"uploads/don_{donation_id}_{file.filename}"
    with open(file_path, "wb")as buffer:
        shutil.copyfileobj(file.file,buffer)
        donation.image_url = file_path
        db.commit()
        return{"status": "Succès","image_path":file_path}
@app.put("/confirm_reception/{donation_id}")
async def confirm_reception(donation_id: int, db: Session = Depends(get_db), x_api_key: str = Depends(api_key_scheme)):
    donation = db.query(DonationDB).filter(DonationDB.id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=404,detail="Don non trouvé")
    donation.status = "Recu et livré"
    db.commit()
    return {"status":"success","message": f"Le don ID {donation_id} ({donation.nom})a été marqué comme recu.","new_status": donation.status}
if __name__ == "__main__":
 import uvicorn 
 uvicorn.run(app,host="127.0.0.1",port=8000)